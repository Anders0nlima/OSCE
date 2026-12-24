from datetime import UTC, datetime
import io

from httpx import AsyncClient
import openpyxl
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.evaluation import Evaluation
from app.models.user import User, UserRole


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.mark.asyncio
async def test_conference_revisions_audit_and_excel_export(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    coord = User(name="Prof Coordenador", email="coord@famed.ufpa.br", role=UserRole.PROFESSOR)
    stu1 = User(
        name="Ana Beatriz",
        email="ana@icen.ufpa.br",
        registration_number="2026010",
        role=UserRole.STUDENT,
    )
    stu2 = User(
        name="Carlos Eduardo",
        email="carlos@icen.ufpa.br",
        registration_number="2026020",
        role=UserRole.STUDENT,
    )
    stu_absent = User(
        name="Daniel Faltante",
        email="daniel@icen.ufpa.br",
        registration_number="2026030",
        role=UserRole.STUDENT,
    )
    db_session.add_all([coord, stu1, stu2, stu_absent])
    await db_session.commit()

    # 1. Cria exame em escala proporcional (0-10), vincula coordenador na Estacao 1 e turma
    exam = (
        await client.post(
            "/api/v1/exams",
            headers=_auth_header(coord),
            json={
                "title": "OSCE MD11 - Manhã",
                "academic_term": "2026.1",
                "discipline": "MD11",
                "shift": "MANHA",
                "grading_rule": "PROPORTIONAL_SCALE",
                "target_scale": 10.0,
            },
        )
    ).json()
    exam_id = exam["id"]

    await client.post(
        f"/api/v1/exams/{exam_id}/staff",
        headers=_auth_header(coord),
        json={"user_id": coord.id, "staff_role": "COORDINATOR", "assigned_station_number": 1},
    )
    await client.post(
        f"/api/v1/exams/{exam_id}/students",
        headers=_auth_header(coord),
        json={"user_ids": [stu1.id, stu2.id, stu_absent.id]},
    )

    st1 = (
        await client.post(
            f"/api/v1/exams/{exam_id}/stations",
            headers=_auth_header(coord),
            json={"station_number": 1, "title": "Estação 1 — IAM"},
        )
    ).json()

    st1 = (
        await client.put(
            f"/api/v1/stations/{st1['id']}/checklist",
            headers=_auth_header(coord),
            json={
                "blocks": [
                    {
                        "title": "Diagnóstico e Conduta",
                        "items": [
                            {
                                "prompt": "Solicitou ECG?",
                                "item_type": "BINARY",
                                "options": [
                                    {"id": "sim", "label": "Sim", "points": 0.5},
                                    {"id": "nao", "label": "Não", "points": 0.0},
                                ],
                            },
                            {
                                "prompt": "Estabeleceu diagnóstico?",
                                "item_type": "GRADED",
                                "options": [
                                    {"id": "sat", "label": "IAMCSST", "points": 0.5},
                                    {"id": "par", "label": "SCA", "points": 0.2},
                                    {"id": "ins", "label": "Não", "points": 0.0},
                                ],
                            },
                        ],
                    }
                ]
            },
        )
    ).json()

    item_ecg = st1["checklist_blocks"][0]["items"][0]["id"]
    item_diag = st1["checklist_blocks"][0]["items"][1]["id"]

    assert (
        await client.post(f"/api/v1/exams/{exam_id}/open", headers=_auth_header(coord))
    ).status_code == 200

    # 2. Avalia stu1 (0.5 + 0.2 = 0.7) e stu2 (0.5 + 0.0 = 0.5)
    await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(coord),
        json={
            "items": [
                {
                    "client_uuid": "uuid-stu1",
                    "exam_id": exam_id,
                    "station_id": st1["id"],
                    "student_id": stu1.id,
                    "answers": {str(item_ecg): "sim", str(item_diag): "par"},
                    "student_feedback": "Citou SCA corretamente.",
                    "internal_note": "Conferir se mencionou supra.",
                    "evaluated_at": datetime.now(UTC).isoformat(),
                },
                {
                    "client_uuid": "uuid-stu2",
                    "exam_id": exam_id,
                    "station_id": st1["id"],
                    "student_id": stu2.id,
                    "answers": {str(item_ecg): "sim", str(item_diag): "ins"},
                    "evaluated_at": datetime.now(UTC).isoformat(),
                },
            ]
        },
    )

    # 3. Encerra aplicacao e marca stu_absent como ABSENT
    close_resp = await client.post(
        f"/api/v1/exams/{exam_id}/close", headers=_auth_header(coord)
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "CLOSED"

    abs_resp = await client.patch(
        f"/api/v1/exams/{exam_id}/students/{stu_absent.id}/absence",
        headers=_auth_header(coord),
        json={"status": "ABSENT", "justification": "Não compareceu ao turno da manhã"},
    )
    assert abs_resp.status_code == 200
    assert abs_resp.json()["summary"]["absent_students"] == 1
    assert abs_resp.json()["summary"]["pending_cells"] == 0

    # 4. Revisao 1: altera pontuacao parcial de 'SCA' de 0.2 para 0.3 e recalcula em massa
    upd_item_resp = await client.post(
        f"/api/v1/exams/{exam_id}/revisions/update-item",
        headers=_auth_header(coord),
        json={
            "station_id": st1["id"],
            "item_id": item_diag,
            "options": [
                {"id": "sat", "label": "IAMCSST", "points": 0.5},
                {"id": "par", "label": "SCA", "points": 0.3},
                {"id": "ins", "label": "Não", "points": 0.0},
            ],
            "justification": "Banca decidiu valorizar diagnóstico sindrômico SCA para 0,3.",
        },
    )
    assert upd_item_resp.status_code == 200
    assert upd_item_resp.json()["affected_evaluations"] == 2

    # Confirma que raw_score (0.7) e raw_answers ficaram preservados, mas final_score virou 0.8
    ev1 = (
        await db_session.execute(
            select(Evaluation).where(
                Evaluation.exam_id == exam_id, Evaluation.student_id == stu1.id
            )
        )
    ).scalar_one()
    assert ev1.raw_score == 0.7
    assert ev1.final_score == 0.8

    # 5. Revisao 2: anula item_ecg concedendo pontuacao maxima para todos (ou testando REMOVE_FROM_TOTAL)
    annul_resp = await client.post(
        f"/api/v1/exams/{exam_id}/revisions/annul-item",
        headers=_auth_header(coord),
        json={
            "station_id": st1["id"],
            "item_id": item_ecg,
            "mode": "REMOVE_FROM_TOTAL",
            "justification": "ECG estava borrado na impressão.",
        },
    )
    assert annul_resp.status_code == 200

    await db_session.refresh(ev1)
    assert ev1.raw_score == 0.7  # original preservado!
    assert ev1.final_score == 0.3  # apenas item_diag (0.3)

    # Restaura item_ecg -> volta para 0.5 + 0.3 = 0.8
    restore_resp = await client.post(
        f"/api/v1/exams/{exam_id}/revisions/annul-item",
        headers=_auth_header(coord),
        json={
            "station_id": st1["id"],
            "item_id": item_ecg,
            "mode": "RESTORE",
            "justification": "ECG conferido e válido.",
        },
    )
    assert restore_resp.status_code == 200

    # 6. Lista apenas alunos impactados com observacoes (deve trazer apenas stu1!)
    imp_resp = await client.get(
        f"/api/v1/exams/{exam_id}/stations/{st1['id']}/impacted?only_with_notes=true",
        headers=_auth_header(coord),
    )
    assert imp_resp.status_code == 200
    assert len(imp_resp.json()) == 1
    assert imp_resp.json()[0]["student_id"] == stu1.id

    # Correcao individual de stu2 (passa item_diag para 'par' = 0.3 -> final_score 0.8)
    conf_before = (
        await client.get(f"/api/v1/exams/{exam_id}/conference", headers=_auth_header(coord))
    ).json()
    stu2_cell = next(r for r in conf_before["rows"] if r["student_id"] == stu2.id)["cells"][0]
    adj_resp = await client.post(
        f"/api/v1/exams/{exam_id}/revisions/evaluations/{stu2_cell['evaluation_id']}",
        headers=_auth_header(coord),
        json={
            "current_answers": {str(item_ecg): "sim", str(item_diag): "par"},
            "student_feedback": "Ajuste pós-conferência.",
            "justification": "Avaliador confirmou fala oral do aluno.",
        },
    )
    assert adj_resp.status_code == 200

    # 7. Confirma historico de auditoria completo
    logs = (
        await client.get(f"/api/v1/exams/{exam_id}/audit-logs", headers=_auth_header(coord))
    ).json()
    assert len(logs) == 6  # CLOSE + ABSENCE + UPDATE_ITEM + ANNUL + RESTORE + ADJUST

    # 8. Exportacao Excel (.xlsx) e verificacao das 3 abas
    xlsx_resp = await client.get(
        f"/api/v1/exams/{exam_id}/export-excel", headers=_auth_header(coord)
    )
    assert xlsx_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_resp.content))
    assert wb.sheetnames == ["Consolidado", "Detalhamento por Item", "Auditoria"]

    ws_cons = wb["Consolidado"]
    rows_cons = list(ws_cons.iter_rows(values_only=True))
    # Linha de Ana Beatriz deve ter Nota Final 8.0 (0.8 / 1.0 * 10)
    ana_row = next(r for r in rows_cons if r[0] == "Ana Beatriz")
    assert ana_row[-1] == 8.0
    dan_row = next(r for r in rows_cons if r[0] == "Daniel Faltante")
    assert dan_row[2] == "Ausente"
    assert dan_row[-1] == 0.0
    wb.close()
