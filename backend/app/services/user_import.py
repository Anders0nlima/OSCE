import csv
from dataclasses import dataclass
import io
import unicodedata

from fastapi import HTTPException, status
import openpyxl
from pydantic import BaseModel, EmailStr, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
from app.schemas.user import ImportIssue, UserImportResult, UserPublic


class _EmailCheck(BaseModel):
    email: EmailStr


@dataclass
class _ParsedRow:
    row_number: int
    name: str
    email: str
    registration_number: str | None
    role: UserRole


def _normalize_header(raw: object) -> str:
    text = str(raw or "").strip().lower()
    text = "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )
    return text.replace("_", " ").replace("-", " ")


def _parse_role(raw: object, default_role: UserRole) -> UserRole | None:
    text = _normalize_header(raw)
    if not text:
        return default_role
    mapping = {
        "admin": UserRole.ADMIN,
        "administrador": UserRole.ADMIN,
        "professor": UserRole.PROFESSOR,
        "docente": UserRole.PROFESSOR,
        "student": UserRole.STUDENT,
        "estudante": UserRole.STUDENT,
        "aluno": UserRole.STUDENT,
        "aluna": UserRole.STUDENT,
    }
    return mapping.get(text)


def _read_spreadsheet_rows(file_bytes: bytes, filename: str) -> list[list[object]]:
    lower_name = (filename or "").lower()
    if lower_name.endswith(".xlsx") or lower_name.endswith(".xlsm"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não foi possível ler o arquivo Excel (.xlsx). Verifique se está íntegro.",
            ) from exc
        ws = wb.active
        if ws is None:
            return []
        rows = [list(row) for row in ws.iter_rows(values_only=True)]
        wb.close()
        return rows

    if lower_name.endswith(".csv"):
        decoded: str | None = None
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                decoded = file_bytes.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Codificação do arquivo CSV não suportada. Salve em UTF-8.",
            )

        sample = decoded[:2048]
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.reader(io.StringIO(decoded), delimiter=delimiter)
        return [list(row) for row in reader]

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Formato inválido. Envie um arquivo .xlsx ou .csv.",
    )


def _find_column_indexes(header_row: list[object]) -> dict[str, int]:
    normalized = [_normalize_header(cell) for cell in header_row]
    col_map: dict[str, int] = {}

    name_aliases = {"nome", "name", "nome completo", "aluno", "estudante", "professor", "docente"}
    email_aliases = {"email", "e mail", "email institucional", "correio", "correio eletronico"}
    reg_aliases = {"matricula", "registration number", "registro", "siape", "ra"}
    role_aliases = {"perfil", "role", "tipo"}

    for idx, col_name in enumerate(normalized):
        if col_name in name_aliases and "name" not in col_map:
            col_map["name"] = idx
        elif col_name in email_aliases and "email" not in col_map:
            col_map["email"] = idx
        elif col_name in reg_aliases and "registration_number" not in col_map:
            col_map["registration_number"] = idx
        elif col_name in role_aliases and "role" not in col_map:
            col_map["role"] = idx

    return col_map


def build_import_template_xlsx() -> bytes:
    """Gera uma planilha modelo padronizada para importacao de usuarios."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Usuarios"
    ws.append(["Nome", "Email", "Matricula", "Perfil"])
    ws.append(["Maria Silva", "maria.silva@icen.ufpa.br", "202611001", "STUDENT"])
    ws.append(["Prof. Joao Santos", "joao.santos@famed.ufpa.br", "1988001", "PROFESSOR"])

    for col_letter, width in (("A", 30), ("B", 34), ("C", 18), ("D", 14)):
        ws.column_dimensions[col_letter].width = width

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


async def process_user_import(
    db: AsyncSession,
    file_bytes: bytes,
    filename: str,
    default_role: UserRole = UserRole.STUDENT,
    allow_role_override: bool = True,
    dry_run: bool = False,
) -> tuple[UserImportResult, list[User]]:
    """Valida e importa usuarios em lote com upsert inteligente por email ou matricula."""
    raw_rows = _read_spreadsheet_rows(file_bytes, filename)
    if not raw_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A planilha enviada está vazia.",
        )

    col_map = _find_column_indexes(raw_rows[0])
    if "name" not in col_map or "email" not in col_map:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cabeçalho inválido. A planilha deve conter ao menos as colunas 'Nome' e 'Email' (e opcionalmente 'Matricula' e 'Perfil').",
        )

    issues: list[ImportIssue] = []
    parsed_rows: list[_ParsedRow] = []
    seen_emails: dict[str, int] = {}
    seen_regs: dict[str, int] = {}
    non_empty_rows = 0

    for row_idx, row in enumerate(raw_rows[1:], start=2):
        if not any(str(cell or "").strip() for cell in row):
            continue
        non_empty_rows += 1

        def get_cell(key: str) -> str:
            idx = col_map.get(key)
            if idx is None or idx >= len(row):
                return ""
            val = row[idx]
            if val is None:
                return ""
            if isinstance(val, float) and val.is_integer():
                return str(int(val))
            return str(val).strip()

        raw_name = get_cell("name")
        raw_email = get_cell("email").lower()
        raw_reg = get_cell("registration_number") or None
        raw_role = get_cell("role")

        row_has_error = False
        if not raw_name:
            issues.append(
                ImportIssue(
                    row_number=row_idx,
                    name=raw_name,
                    email=raw_email,
                    registration_number=raw_reg or "",
                    severity="error",
                    message="Nome obrigatório.",
                )
            )
            row_has_error = True

        if not raw_email:
            issues.append(
                ImportIssue(
                    row_number=row_idx,
                    name=raw_name,
                    email=raw_email,
                    registration_number=raw_reg or "",
                    severity="error",
                    message="E-mail vazio.",
                )
            )
            row_has_error = True
        else:
            try:
                _EmailCheck(email=raw_email)
            except ValidationError:
                issues.append(
                    ImportIssue(
                        row_number=row_idx,
                        name=raw_name,
                        email=raw_email,
                        registration_number=raw_reg or "",
                        severity="error",
                        message=f"E-mail inválido: '{raw_email}'.",
                    )
                )
                row_has_error = True

        resolved_role = default_role
        if allow_role_override and raw_role:
            parsed_role = _parse_role(raw_role, default_role)
            if parsed_role is None:
                issues.append(
                    ImportIssue(
                        row_number=row_idx,
                        name=raw_name,
                        email=raw_email,
                        registration_number=raw_reg or "",
                        severity="error",
                        message=f"Perfil inválido '{raw_role}'. Use ADMIN, PROFESSOR ou STUDENT.",
                    )
                )
                row_has_error = True
            else:
                resolved_role = parsed_role

        if raw_email and raw_email in seen_emails:
            issues.append(
                ImportIssue(
                    row_number=row_idx,
                    name=raw_name,
                    email=raw_email,
                    registration_number=raw_reg or "",
                    severity="warning",
                    message=f"E-mail duplicado na planilha (já apareceu na linha {seen_emails[raw_email]}). Linha ignorada.",
                )
            )
            continue

        if raw_reg and raw_reg in seen_regs:
            issues.append(
                ImportIssue(
                    row_number=row_idx,
                    name=raw_name,
                    email=raw_email,
                    registration_number=raw_reg or "",
                    severity="warning",
                    message=f"Matrícula duplicada na planilha (já apareceu na linha {seen_regs[raw_reg]}). Linha ignorada.",
                )
            )
            continue

        if row_has_error:
            continue

        seen_emails[raw_email] = row_idx
        if raw_reg:
            seen_regs[raw_reg] = row_idx

        parsed_rows.append(
            _ParsedRow(
                row_number=row_idx,
                name=raw_name,
                email=raw_email,
                registration_number=raw_reg,
                role=resolved_role,
            )
        )

    existing_users = (await db.execute(select(User))).scalars().all()
    by_email = {u.email.lower(): u for u in existing_users}
    by_reg = {u.registration_number: u for u in existing_users if u.registration_number}

    created_count = 0
    reused_count = 0
    updated_count = 0
    processed_users: list[User] = []

    for item in parsed_rows:
        user_by_email = by_email.get(item.email)
        user_by_reg = by_reg.get(item.registration_number) if item.registration_number else None

        if user_by_email and user_by_reg and user_by_email.id != user_by_reg.id:
            issues.append(
                ImportIssue(
                    row_number=item.row_number,
                    name=item.name,
                    email=item.email,
                    registration_number=item.registration_number or "",
                    severity="error",
                    message="Conflito na base: o e-mail e a matrícula informados pertencem a usuários diferentes.",
                )
            )
            continue

        existing = user_by_email or user_by_reg
        if existing is None:
            new_user = User(
                name=item.name,
                email=item.email,
                registration_number=item.registration_number,
                role=item.role,
                is_active=True,
            )
            created_count += 1
            if not dry_run:
                db.add(new_user)
                await db.flush()
                by_email[new_user.email.lower()] = new_user
                if new_user.registration_number:
                    by_reg[new_user.registration_number] = new_user
            processed_users.append(new_user)
        else:
            reused_count += 1
            changed = False

            # Nao rebaixa ADMIN/PROFESSOR durante importacao de turma de alunos
            if not allow_role_override and existing.role != UserRole.STUDENT:
                issues.append(
                    ImportIssue(
                        row_number=item.row_number,
                        name=item.name,
                        email=item.email,
                        registration_number=item.registration_number or "",
                        severity="warning",
                        message=f"Usuário já cadastrado com perfil {existing.role.value}; perfil preservado.",
                    )
                )

            if not dry_run:
                if item.name and existing.name != item.name:
                    existing.name = item.name
                    changed = True
                if item.registration_number and not existing.registration_number:
                    existing.registration_number = item.registration_number
                    by_reg[item.registration_number] = existing
                    changed = True
                if allow_role_override and existing.role != item.role:
                    existing.role = item.role
                    changed = True
            if changed:
                updated_count += 1
            processed_users.append(existing)

    if not dry_run:
        await db.commit()
        for u in processed_users:
            if u.id is not None:
                await db.refresh(u)

    error_count = sum(1 for i in issues if i.severity == "error")
    warning_count = sum(1 for i in issues if i.severity == "warning")

    # Em dry_run, novos usuarios nao tem id/created_at persistidos no banco; retornamos apenas os existentes ou preview limpo
    public_users = [
        UserPublic.model_validate(u)
        for u in processed_users
        if getattr(u, "id", None) is not None
    ]

    result = UserImportResult(
        dry_run=dry_run,
        total_rows=non_empty_rows,
        valid_rows=len(processed_users),
        created_count=created_count,
        reused_count=reused_count,
        updated_count=updated_count,
        error_count=error_count,
        warning_count=warning_count,
        issues=issues,
        users=public_users,
    )
    return result, processed_users
