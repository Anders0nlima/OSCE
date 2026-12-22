from types import SimpleNamespace

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.exam import GradingRule
from app.models.user import User, UserRole
from app.services.scoring import (
    calculate_final_exam_score,
    calculate_station_max_score,
    calculate_station_score,
)


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


def test_scoring_md11_station1_penalties_and_floor_at_zero() -> None:
    """Estacao 1 Manha (Joelho): penalidades -0,05 e item graduado (0,3 / 0,15 / 0)."""
    blocks = [
        SimpleNamespace(
            id=1,
            max_score=None,
            items=[
                SimpleNamespace(
                    id=101,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[
                        {"id": "sim", "label": "Sim", "points": 0.0},
                        {"id": "nao", "label": "Não", "points": -0.05},
                    ],
                ),
                SimpleNamespace(
                    id=102,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[
                        {"id": "sim", "label": "Sim", "points": 0.0},
                        {"id": "nao", "label": "Não", "points": -0.05},
                    ],
                ),
                SimpleNamespace(
                    id=103,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[
                        {"id": "osteo", "label": "Osteoartrite", "points": 0.3},
                        {"id": "artrose", "label": "Artrose", "points": 0.15},
                        {"id": "nao", "label": "Não", "points": 0.0},
                    ],
                ),
            ],
        )
    ]

    assert calculate_station_max_score(blocks) == 0.3

    # Acertou parcialmente (Artrose = 0,15) mas esqueceu de se apresentar (-0,05)
    res_partial = calculate_station_score(
        blocks, {"101": "nao", "102": "sim", "103": "artrose"}, floor_at_zero=True
    )
    assert res_partial.final_score == 0.1

    # So penalidades: trava em 0.0 quando floor_at_zero=True
    res_zero = calculate_station_score(
        blocks, {"101": "nao", "102": "nao", "103": "nao"}, floor_at_zero=True
    )
    assert res_zero.raw_score == -0.1
    assert res_zero.final_score == 0.0

    # Sem trava, preserva valor negativo
    res_neg = calculate_station_score(
        blocks, {"101": "nao", "102": "nao", "103": "nao"}, floor_at_zero=False
    )
    assert res_neg.final_score == -0.1


def test_scoring_md11_station3_block_cap() -> None:
    """Estacao 3 Manha: 4 exames somam 0,35 mas bloco tem teto maximo de 0,3."""
    blocks = [
        SimpleNamespace(
            id=1,
            max_score=0.3,
            items=[
                SimpleNamespace(
                    id=201,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[{"id": "s", "label": "Sim", "points": 0.1}, {"id": "n", "label": "Não", "points": 0.0}],
                ),
                SimpleNamespace(
                    id=202,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[{"id": "s", "label": "Sim", "points": 0.1}, {"id": "n", "label": "Não", "points": 0.0}],
                ),
                SimpleNamespace(
                    id=203,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[{"id": "s", "label": "Sim", "points": 0.1}, {"id": "n", "label": "Não", "points": 0.0}],
                ),
                SimpleNamespace(
                    id=204,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[{"id": "s", "label": "Sim", "points": 0.05}, {"id": "n", "label": "Não", "points": 0.0}],
                ),
            ],
        ),
        SimpleNamespace(
            id=2,
            max_score=None,
            items=[
                SimpleNamespace(
                    id=205,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[{"id": "s", "label": "IAMCSST", "points": 0.3}, {"id": "n", "label": "Não", "points": 0.0}],
                )
            ],
        ),
    ]

    assert calculate_station_max_score(blocks) == 0.6

    res = calculate_station_score(
        blocks, {"201": "s", "202": "s", "203": "s", "204": "s", "205": "s"}
    )
    assert res.block_scores[1] == 0.3
    assert res.final_score == 0.6


def test_scoring_md11_station4_tarde_eliminatory_and_proportional_final() -> None:
    """Estacao 4 Tarde: nao indicar IOT zera toda a estacao; nota final proporcional (x10/12)."""
    blocks = [
        SimpleNamespace(
            id=1,
            max_score=None,
            items=[
                SimpleNamespace(
                    id=301,
                    is_annulled=False,
                    eliminatory_option_id=None,
                    options=[{"id": "s", "label": "Sim", "points": 0.5}, {"id": "n", "label": "Não", "points": 0.0}],
                ),
                SimpleNamespace(
                    id=302,
                    is_annulled=False,
                    eliminatory_option_id="nao_iot",
                    options=[
                        {"id": "iot", "label": "Indicou IOT", "points": 0.5},
                        {"id": "nao_iot", "label": "Não indicou IOT", "points": 0.0},
                    ],
                ),
            ],
        )
    ]

    res_elim = calculate_station_score(blocks, {"301": "s", "302": "nao_iot"})
    assert res_elim.eliminated is True
    assert res_elim.final_score == 0.0

    # Conversao proporcional: soma 9.6 de 12.0 -> 8.0 na escala 0-10
    final_grade = calculate_final_exam_score(
        station_scores=[0.8] * 12,
        station_weights=[1.0] * 12,
        station_max_scores=[1.0] * 12,
        grading_rule=GradingRule.PROPORTIONAL_SCALE,
        target_scale=10.0,
    )
    assert final_grade == 8.0


@pytest.mark.asyncio
async def test_stations_checklist_attachments_and_open_safety_lock(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    prof = User(name="Coordenador", email="coord@famed.ufpa.br", role=UserRole.PROFESSOR)
    evaluator = User(name="Avaliador", email="aval@famed.ufpa.br", role=UserRole.PROFESSOR)
    student = User(name="Aluno", email="aluno@icen.ufpa.br", role=UserRole.STUDENT)
    db_session.add_all([prof, evaluator, student])
    await db_session.commit()

    # 1. Cria exame
    exam = (
        await client.post(
            "/api/v1/exams",
            headers=_auth_header(prof),
            json={
                "title": "OSCE MD11 26.1 - Manhã",
                "academic_term": "2026.1",
                "discipline": "MD11",
                "shift": "MANHA",
            },
        )
    ).json()
    exam_id = exam["id"]

    # 2. Readiness inicial falha por falta de alunos e estacoes
    r1 = (
        await client.get(f"/api/v1/exams/{exam_id}/readiness", headers=_auth_header(prof))
    ).json()
    assert r1["is_ready"] is False
    assert {i["step"] for i in r1["issues"]} == {"students", "stations"}

    # Tentativa de abrir prova falha (400)
    assert (
        await client.post(f"/api/v1/exams/{exam_id}/open", headers=_auth_header(prof))
    ).status_code == 400

    # 3. Cria Estacao 1 com componentes e metadados do Blueprint
    st_resp = await client.post(
        f"/api/v1/exams/{exam_id}/stations",
        headers=_auth_header(prof),
        json={
            "title": "Estação 1 — Dor no Joelho",
            "major_area": "MFC",
            "system_name": "Musculo-Esquelético",
            "competency": "Exame Físico",
            "scenario": "AMBULATÓRIO",
            "clinical_case": "Osteoartrite de Joelho",
            "use_door_command": True,
            "door_command": "Paciente com dor no joelho esquerdo há 4 anos.",
            "use_actor_script": True,
            "actor_script": "Referir estalos e piora ao subir escadas.",
        },
    )
    assert st_resp.status_code == 201
    station_id = st_resp.json()["id"]

    # 4. Salva checklist com penalidade e teto de bloco
    chk_resp = await client.put(
        f"/api/v1/stations/{station_id}/checklist",
        headers=_auth_header(prof),
        json={
            "blocks": [
                {
                    "title": "Comunicação e Higiene",
                    "max_score": None,
                    "items": [
                        {
                            "prompt": "Apresentou-se ao paciente?",
                            "item_type": "BINARY",
                            "evaluated_by_actor": True,
                            "options": [
                                {"id": "sim", "label": "Sim", "points": 0.0},
                                {"id": "nao", "label": "Não", "points": -0.05},
                            ],
                        }
                    ],
                },
                {
                    "title": "Exame Físico",
                    "max_score": 0.7,
                    "items": [
                        {
                            "prompt": "Realizou inspeção e palpação do joelho?",
                            "item_type": "GRADED",
                            "options": [
                                {"id": "sat", "label": "Satisfatório", "points": 0.7},
                                {"id": "par", "label": "Parcial", "points": 0.35},
                                {"id": "ins", "label": "Insatisfatório", "points": 0.0},
                            ],
                        }
                    ],
                },
            ]
        },
    )
    assert chk_resp.status_code == 200
    assert chk_resp.json()["max_score"] == 0.7

    # 5. Upload de anexo (valido e invalido)
    bad_att = await client.post(
        f"/api/v1/stations/{station_id}/attachments",
        headers=_auth_header(prof),
        files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_att.status_code == 400

    good_att = await client.post(
        f"/api/v1/stations/{station_id}/attachments",
        headers=_auth_header(prof),
        data={"label": "Radiografia do Joelho"},
        files={"file": ("rx_joelho.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )
    assert good_att.status_code == 201
    att_id = good_att.json()["id"]

    dl_resp = await client.get(
        f"/api/v1/stations/{station_id}/attachments/{att_id}/file",
        headers=_auth_header(prof),
    )
    assert dl_resp.status_code == 200

    # 6. Vincula estudante e avaliador na Estacao 1 -> Trava libera abertura!
    await client.post(
        f"/api/v1/exams/{exam_id}/students",
        headers=_auth_header(prof),
        json={"user_ids": [student.id]},
    )

    # Ainda falta alocar avaliador para Estacao 1
    r2 = (
        await client.get(f"/api/v1/exams/{exam_id}/readiness", headers=_auth_header(prof))
    ).json()
    assert r2["is_ready"] is False
    assert r2["issues"][0]["step"] == "staff"

    await client.post(
        f"/api/v1/exams/{exam_id}/staff",
        headers=_auth_header(prof),
        json={
            "user_id": evaluator.id,
            "staff_role": "EVALUATOR",
            "assigned_station_number": 1,
        },
    )

    open_resp = await client.post(
        f"/api/v1/exams/{exam_id}/open",
        headers=_auth_header(prof),
    )
    assert open_resp.status_code == 200
    assert open_resp.json()["status"] == "OPEN"
