import io

from httpx import AsyncClient
import openpyxl
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.user import User, UserRole


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.role)
    return {"Authorization": f"Bearer {token}"}


def _build_xlsx_bytes(rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


@pytest.mark.asyncio
async def test_admin_user_crud_and_permissions(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = User(name="Admin", email="admin@famed.ufpa.br", role=UserRole.ADMIN)
    prof = User(name="Prof", email="prof@famed.ufpa.br", role=UserRole.PROFESSOR)
    student = User(name="Aluno", email="aluno@icen.ufpa.br", role=UserRole.STUDENT)
    db_session.add_all([admin, prof, student])
    await db_session.commit()

    # Admin cria usuario
    create_resp = await client.post(
        "/api/v1/users",
        headers=_auth_header(admin),
        json={
            "name": "Prof Novo",
            "email": "prof.novo@famed.ufpa.br",
            "registration_number": "SIAPE123",
            "role": "PROFESSOR",
        },
    )
    assert create_resp.status_code == 201
    new_id = create_resp.json()["id"]

    # Professor nao pode criar usuario nem alterar perfis
    assert (
        await client.post(
            "/api/v1/users",
            headers=_auth_header(prof),
            json={"name": "X", "email": "x@ufpa.br", "role": "STUDENT"},
        )
    ).status_code == 403

    # Professor pode listar/buscar usuarios para montar equipe/turma
    list_resp = await client.get(
        "/api/v1/users?search=SIAPE123",
        headers=_auth_header(prof),
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Estudante nao pode listar usuarios
    assert (
        await client.get("/api/v1/users", headers=_auth_header(student))
    ).status_code == 403

    # Admin atualiza usuario
    patch_resp = await client.patch(
        f"/api/v1/users/{new_id}",
        headers=_auth_header(admin),
        json={"name": "Prof Atualizado", "is_active": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Prof Atualizado"
    assert patch_resp.json()["is_active"] is False


@pytest.mark.asyncio
async def test_batch_user_import_xlsx_and_csv_upsert_without_duplicates(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    admin = User(name="Admin", email="admin@famed.ufpa.br", role=UserRole.ADMIN)
    db_session.add(admin)
    await db_session.commit()

    xlsx_bytes = _build_xlsx_bytes(
        [
            ["Nome", "Email", "Matricula", "Perfil"],
            ["Alexandre Brunoro", "alexandre@icen.ufpa.br", "202601", "STUDENT"],
            ["Aline Melo", "aline@icen.ufpa.br", "202602", "STUDENT"],
            ["Linha Sem Email", "", "202603", "STUDENT"],
            ["Duplicado Email", "alexandre@icen.ufpa.br", "202609", "STUDENT"],
            ["Profa Ana", "ana@famed.ufpa.br", "SIAPE99", "PROFESSOR"],
        ]
    )

    # 1. Dry-run valida sem persistir
    dry_resp = await client.post(
        "/api/v1/users/import?dry_run=true",
        headers=_auth_header(admin),
        files={
            "file": (
                "turma.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert dry_resp.status_code == 200
    dry_data = dry_resp.json()
    assert dry_data["created_count"] == 3
    assert dry_data["error_count"] == 1
    assert dry_data["warning_count"] == 1

    # Confirma que dry-run nao gravou no banco
    total_before = (await db_session.execute(select(func.count(User.id)))).scalar_one()
    assert total_before == 1

    # 2. Importacao real
    import_resp = await client.post(
        "/api/v1/users/import",
        headers=_auth_header(admin),
        files={
            "file": (
                "turma.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["created_count"] == 3

    alex_first = (
        await db_session.execute(select(User).where(User.email == "alexandre@icen.ufpa.br"))
    ).scalar_one()

    # 3. Reimportacao via CSV (separado por ;) com um aluno existente + um novo
    csv_content = (
        "Nome;Email;Matricula\n"
        "Alexandre Brunoro da Cruz;alexandre@icen.ufpa.br;202601\n"
        "Breno Souza;breno@icen.ufpa.br;202604\n"
    ).encode("utf-8")

    csv_resp = await client.post(
        "/api/v1/users/import?default_role=STUDENT",
        headers=_auth_header(admin),
        files={"file": ("novos.csv", csv_content, "text/csv")},
    )
    assert csv_resp.status_code == 200
    csv_data = csv_resp.json()
    assert csv_data["created_count"] == 1
    assert csv_data["reused_count"] == 1

    # Garante mesmo ID reaproveitado e sem duplicidade
    alex_after = (
        await db_session.execute(select(User).where(User.email == "alexandre@icen.ufpa.br"))
    ).scalar_one()
    assert alex_after.id == alex_first.id
    assert alex_after.name == "Alexandre Brunoro da Cruz"


@pytest.mark.asyncio
async def test_exam_wizard_staff_permissions_and_student_import(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    coord = User(name="Coordenador", email="coord@famed.ufpa.br", role=UserRole.PROFESSOR)
    evaluator = User(name="Avaliador", email="aval@famed.ufpa.br", role=UserRole.PROFESSOR)
    existing_student = User(
        name="Aluno Base",
        email="base@icen.ufpa.br",
        registration_number="202699",
        role=UserRole.STUDENT,
    )
    db_session.add_all([coord, evaluator, existing_student])
    await db_session.commit()

    # 1. Cria OSCE da manha
    create_resp = await client.post(
        "/api/v1/exams",
        headers=_auth_header(coord),
        json={
            "title": "OSCE MD11 26.1 - Manhã",
            "academic_term": "2026.1",
            "discipline": "MD11",
            "semester": "11º Semestre",
            "exam_date": "2026-06-15",
            "shift": "MANHA",
            "station_duration_minutes": 10,
            "grading_rule": "PROPORTIONAL_SCALE",
            "target_scale": 10.0,
            "floor_at_zero": True,
        },
    )
    assert create_resp.status_code == 201
    exam = create_resp.json()
    exam_id = exam["id"]
    assert exam["status"] == "DRAFT"
    assert len(exam["staff_members"]) == 1
    assert exam["staff_members"][0]["staff_role"] == "COORDINATOR"

    # 2. Salvamento em rascunho (PATCH)
    patch_resp = await client.patch(
        f"/api/v1/exams/{exam_id}",
        headers=_auth_header(coord),
        json={"station_duration_minutes": 8},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["station_duration_minutes"] == 8

    # 3. Vincula avaliador na estacao 1
    staff_resp = await client.post(
        f"/api/v1/exams/{exam_id}/staff",
        headers=_auth_header(coord),
        json={
            "user_id": evaluator.id,
            "staff_role": "EVALUATOR",
            "assigned_station_number": 1,
        },
    )
    assert staff_resp.status_code == 200
    assert staff_resp.json()["staff_count"] == 2

    # Avaliador consegue ver a prova, mas nao pode edita-la
    assert (
        await client.get(f"/api/v1/exams/{exam_id}", headers=_auth_header(evaluator))
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/exams/{exam_id}",
            headers=_auth_header(evaluator),
            json={"title": "Tentativa"},
        )
    ).status_code == 403

    # Nao pode remover o unico coordenador
    assert (
        await client.delete(
            f"/api/v1/exams/{exam_id}/staff/{coord.id}",
            headers=_auth_header(coord),
        )
    ).status_code == 400

    # 4. Vincula aluno ja cadastrado na base e importa planilha com esse mesmo aluno + 1 novo
    enroll_resp = await client.post(
        f"/api/v1/exams/{exam_id}/students",
        headers=_auth_header(coord),
        json={"user_ids": [existing_student.id]},
    )
    assert enroll_resp.status_code == 200
    assert enroll_resp.json()["students_count"] == 1

    turma_xlsx = _build_xlsx_bytes(
        [
            ["Nome", "Email", "Matricula"],
            ["Aluno Base", "base@icen.ufpa.br", "202699"],
            ["Aluna Nova", "nova@icen.ufpa.br", "202688"],
        ]
    )
    imp_resp = await client.post(
        f"/api/v1/exams/{exam_id}/students/import",
        headers=_auth_header(coord),
        files={
            "file": (
                "turma_md11.xlsx",
                turma_xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp_resp.status_code == 200
    imp_data = imp_resp.json()
    assert imp_data["reused_count"] == 1
    assert imp_data["created_count"] == 1
    assert imp_data["enrolled_count"] == 1  # Aluno Base ja estava inscrito!

    detail = (
        await client.get(f"/api/v1/exams/{exam_id}", headers=_auth_header(coord))
    ).json()
    assert detail["students_count"] == 2

    # 5. Remove aluno e exclui rascunho
    del_stu = await client.delete(
        f"/api/v1/exams/{exam_id}/students/{existing_student.id}",
        headers=_auth_header(coord),
    )
    assert del_stu.status_code == 200
    assert del_stu.json()["students_count"] == 1

    del_exam = await client.delete(
        f"/api/v1/exams/{exam_id}",
        headers=_auth_header(coord),
    )
    assert del_exam.status_code == 204
