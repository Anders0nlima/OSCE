from datetime import UTC, datetime

from httpx import AsyncClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.evaluation import Evaluation
from app.models.user import User, UserRole


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.mark.asyncio
async def test_evaluator_bundle_sync_idempotency_and_multi_station_concurrency(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    coord = User(name="Coordenador", email="coord@famed.ufpa.br", role=UserRole.PROFESSOR)
    eval1 = User(name="Avaliador 1", email="eval1@famed.ufpa.br", role=UserRole.PROFESSOR)
    eval2 = User(name="Avaliador 2", email="eval2@famed.ufpa.br", role=UserRole.PROFESSOR)
    stu1 = User(
        name="Maria Clara",
        email="maria@icen.ufpa.br",
        registration_number="2026001",
        role=UserRole.STUDENT,
    )
    stu2 = User(
        name="Joao Pedro",
        email="joao@icen.ufpa.br",
        registration_number="2026002",
        role=UserRole.STUDENT,
    )
    db_session.add_all([coord, eval1, eval2, stu1, stu2])
    await db_session.commit()

    # 1. Cria exame, vincula 2 avaliadores e 2 alunos
    exam = (
        await client.post(
            "/api/v1/exams",
            headers=_auth_header(coord),
            json={
                "title": "OSCE MD11 - Manhã",
                "academic_term": "2026.1",
                "discipline": "MD11",
                "shift": "MANHA",
            },
        )
    ).json()
    exam_id = exam["id"]

    await client.post(
        f"/api/v1/exams/{exam_id}/staff",
        headers=_auth_header(coord),
        json={"user_id": eval1.id, "staff_role": "EVALUATOR", "assigned_station_number": 1},
    )
    await client.post(
        f"/api/v1/exams/{exam_id}/staff",
        headers=_auth_header(coord),
        json={"user_id": eval2.id, "staff_role": "EVALUATOR", "assigned_station_number": 2},
    )
    await client.post(
        f"/api/v1/exams/{exam_id}/students",
        headers=_auth_header(coord),
        json={"user_ids": [stu1.id, stu2.id]},
    )

    # 2. Cria Estacao 1 e Estacao 2 com checklists
    st1 = (
        await client.post(
            f"/api/v1/exams/{exam_id}/stations",
            headers=_auth_header(coord),
            json={"station_number": 1, "title": "Estação 1 — Joelho"},
        )
    ).json()
    st1 = (
        await client.put(
            f"/api/v1/stations/{st1['id']}/checklist",
            headers=_auth_header(coord),
            json={
                "blocks": [
                    {
                        "title": "Exame",
                        "items": [
                            {
                                "prompt": "Higienizou as mãos?",
                                "item_type": "BINARY",
                                "options": [
                                    {"id": "sim", "label": "Sim", "points": 0.0},
                                    {"id": "nao", "label": "Não", "points": -0.05},
                                ],
                            },
                            {
                                "prompt": "Palpou joelho?",
                                "item_type": "GRADED",
                                "options": [
                                    {"id": "sat", "label": "Satisfatório", "points": 0.8},
                                    {"id": "par", "label": "Parcial", "points": 0.4},
                                    {"id": "ins", "label": "Insatisfatório", "points": 0.0},
                                ],
                            },
                        ],
                    }
                ]
            },
        )
    ).json()

    st2 = (
        await client.post(
            f"/api/v1/exams/{exam_id}/stations",
            headers=_auth_header(coord),
            json={"station_number": 2, "title": "Estação 2 — Saúde Mental"},
        )
    ).json()
    st2 = (
        await client.put(
            f"/api/v1/stations/{st2['id']}/checklist",
            headers=_auth_header(coord),
            json={
                "blocks": [
                    {
                        "title": "Conduta",
                        "items": [
                            {
                                "prompt": "Investigou risco?",
                                "item_type": "BINARY",
                                "options": [
                                    {"id": "s", "label": "Sim", "points": 1.0},
                                    {"id": "n", "label": "Não", "points": 0.0},
                                ],
                            }
                        ],
                    }
                ]
            },
        )
    ).json()

    # Enquanto DRAFT, avaliador nao ve prova aberta
    assert (
        await client.get("/api/v1/evaluator/exams", headers=_auth_header(eval1))
    ).json() == []

    # Abre a prova
    assert (
        await client.post(f"/api/v1/exams/{exam_id}/open", headers=_auth_header(coord))
    ).status_code == 200

    # 3. Avaliador 1 baixa bundle da Estacao 1
    ev_exams = (
        await client.get("/api/v1/evaluator/exams", headers=_auth_header(eval1))
    ).json()
    assert len(ev_exams) == 1
    assert ev_exams[0]["assigned_station_number"] == 1
    assert ev_exams[0]["stations"][0]["is_assigned_to_me"] is True

    bundle = (
        await client.get(
            f"/api/v1/evaluator/exams/{exam_id}/stations/{st1['id']}/bundle",
            headers=_auth_header(eval1),
        )
    ).json()
    assert len(bundle["students"]) == 2
    assert bundle["already_evaluated"] == []

    st1_item_higiene = st1["checklist_blocks"][0]["items"][0]["id"]
    st1_item_palpa = st1["checklist_blocks"][0]["items"][1]["id"]
    st2_item_risco = st2["checklist_blocks"][0]["items"][0]["id"]

    # 4. Avaliador 1 sincroniza lote offline para stu1 (nota 0.8 - 0.05 = 0.75)
    sync1 = await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(eval1),
        json={
            "items": [
                {
                    "client_uuid": "uuid-eval1-stu1-st1",
                    "exam_id": exam_id,
                    "station_id": st1["id"],
                    "student_id": stu1.id,
                    "answers": {
                        str(st1_item_higiene): "nao",
                        str(st1_item_palpa): "sat",
                    },
                    "student_feedback": "Lembrar de higienizar as mãos.",
                    "internal_note": "Boa postura clínica.",
                    "evaluated_at": datetime.now(UTC).isoformat(),
                }
            ]
        },
    )
    assert sync1.status_code == 200
    r1 = sync1.json()["results"][0]
    assert r1["status"] == "synced"
    assert r1["final_score"] == 0.75

    # 5. Reenvio com o mesmo client_uuid e idempotente (already_synced)
    sync_dup_uuid = await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(eval1),
        json={
            "items": [
                {
                    "client_uuid": "uuid-eval1-stu1-st1",
                    "exam_id": exam_id,
                    "station_id": st1["id"],
                    "student_id": stu1.id,
                    "answers": {},
                    "evaluated_at": datetime.now(UTC).isoformat(),
                }
            ]
        },
    )
    assert sync_dup_uuid.json()["results"][0]["status"] == "already_synced"

    # 6. Outro UUID para o mesmo aluno na MESMA estacao gera conflict (nao sobrescreve)
    sync_conflict = await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(eval1),
        json={
            "items": [
                {
                    "client_uuid": "uuid-outro-dispositivo",
                    "exam_id": exam_id,
                    "station_id": st1["id"],
                    "student_id": stu1.id,
                    "answers": {},
                    "evaluated_at": datetime.now(UTC).isoformat(),
                }
            ]
        },
    )
    assert sync_conflict.json()["results"][0]["status"] == "conflict"

    # 7. Avaliador 2 salva para o MESMO aluno stu1 na Estacao 2 sem interferir na Estacao 1
    sync2 = await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(eval2),
        json={
            "items": [
                {
                    "client_uuid": "uuid-eval2-stu1-st2",
                    "exam_id": exam_id,
                    "station_id": st2["id"],
                    "student_id": stu1.id,
                    "answers": {str(st2_item_risco): "s"},
                    "evaluated_at": datetime.now(UTC).isoformat(),
                }
            ]
        },
    )
    assert sync2.json()["results"][0]["status"] == "synced"
    assert sync2.json()["results"][0]["final_score"] == 1.0

    total_evals = (await db_session.execute(select(func.count(Evaluation.id)))).scalar_one()
    assert total_evals == 2

    # 8. Bundle atualizado ja reflete stu1 como avaliado na estacao 1
    bundle_after = (
        await client.get(
            f"/api/v1/evaluator/exams/{exam_id}/stations/{st1['id']}/bundle",
            headers=_auth_header(eval1),
        )
    ).json()
    assert len(bundle_after["already_evaluated"]) == 1
    assert bundle_after["already_evaluated"][0]["student_id"] == stu1.id

    # 9. Nao permite voltar prova para rascunho depois que ja ha avaliacoes
    assert (
        await client.post(
            f"/api/v1/exams/{exam_id}/back-to-draft", headers=_auth_header(coord)
        )
    ).status_code == 400
