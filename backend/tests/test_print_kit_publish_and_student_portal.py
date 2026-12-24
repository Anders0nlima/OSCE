from datetime import UTC, datetime
import json

from httpx import AsyncClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import conference as conference_router
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.user import User, UserRole
from app.services import pdf_kit


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.mark.asyncio
async def test_print_kit_publish_email_leak_guard_and_student_portal(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    sent_notifications: list[dict[str, str]] = []

    async def fake_send_results_email(
        recipient_email: str,
        recipient_name: str,
        exam_title: str,
        discipline: str,
        academic_term: str,
        settings=None,
    ) -> None:
        sent_notifications.append(
            {
                "email": recipient_email,
                "name": recipient_name,
                "exam_title": exam_title,
            }
        )

    monkeypatch.setattr(
        conference_router, "send_results_published_email", fake_send_results_email
    )

    coord = User(name="Coordenador", email="coord@famed.ufpa.br", role=UserRole.PROFESSOR)
    stu1 = User(
        name="Maria Fernanda",
        email="maria.f@icen.ufpa.br",
        registration_number="2026101",
        role=UserRole.STUDENT,
    )
    stu_other = User(
        name="Outro Aluno",
        email="outro@icen.ufpa.br",
        registration_number="2026999",
        role=UserRole.STUDENT,
    )
    db_session.add_all([coord, stu1, stu_other])
    await db_session.commit()

    # 1. Monta OSCE completo com 1 estacao e anexo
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
        json={"user_ids": [stu1.id]},
    )

    st = (
        await client.post(
            f"/api/v1/exams/{exam_id}/stations",
            headers=_auth_header(coord),
            json={
                "station_number": 1,
                "title": "Estação 1 — Saúde Mental",
                "scenario": "AMBULATÓRIO",
                "use_door_command": True,
                "door_command": "Paciente com tristeza persistente há 3 meses.",
                "use_desk_command": True,
                "desk_command": "1. Avalie risco de suicídio.",
                "use_actor_script": True,
                "actor_script": "Responder apenas se perguntada.",
                "use_examiner_notes": True,
                "examiner_notes": "Observar postura acolhedora.",
                "use_materials": True,
                "materials_list": "Mesa, 2 cadeiras, roteiro impresso.",
            },
        )
    ).json()

    st = (
        await client.put(
            f"/api/v1/stations/{st['id']}/checklist",
            headers=_auth_header(coord),
            json={
                "blocks": [
                    {
                        "title": "Abordagem",
                        "items": [
                            {
                                "prompt": "Perguntou sobre fatores protetores?",
                                "item_type": "GRADED",
                                "options": [
                                    {"id": "sat", "label": "Satisfatório", "points": 1.0},
                                    {"id": "par", "label": "Parcial", "points": 0.5},
                                    {"id": "ins", "label": "Insatisfatório", "points": 0.0},
                                ],
                            }
                        ],
                    }
                ]
            },
        )
    ).json()
    item_id = st["checklist_blocks"][0]["items"][0]["id"]

    # Anexa imagem PNG valida
    await client.post(
        f"/api/v1/stations/{st['id']}/attachments",
        headers=_auth_header(coord),
        data={"label": "Foto Clínica"},
        files={"file": ("foto.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )

    # 2. Testa Kit de Impressao em HTML (padrao vs acessibilidade fonte ampliada + filtro)
    html_std = await client.get(
        f"/api/v1/exams/{exam_id}/print-kit?format=html&large_font=false",
        headers=_auth_header(coord),
    )
    assert html_std.status_code == 200
    assert "10.5pt" in html_std.text
    assert "COMANDO DE PORTA" in html_std.text
    assert "ROTEIRO DO PACIENTE-ATOR" in html_std.text
    assert "data:image/png;base64," in html_std.text

    html_large = await client.get(
        f"/api/v1/exams/{exam_id}/print-kit?format=html&large_font=true&sections=doors,materials",
        headers=_auth_header(coord),
    )
    assert html_large.status_code == 200
    assert "15pt" in html_large.text
    assert "COMANDO DE PORTA" in html_large.text
    assert "MAPA DE MATERIAIS" in html_large.text
    assert "ROTEIRO DO PACIENTE-ATOR" not in html_large.text

    # Testa rota PDF mockando build_print_kit_pdf caso Pango nao exista no Windows bare
    monkeypatch.setattr(
        conference_router,
        "build_print_kit_pdf",
        lambda **kwargs: b"%PDF-1.4\n%fake-pdf",
    )
    pdf_resp = await client.get(
        f"/api/v1/exams/{exam_id}/print-kit?format=pdf",
        headers=_auth_header(coord),
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    # 3. Abre, avalia stu1 e fecha a prova
    await client.post(f"/api/v1/exams/{exam_id}/open", headers=_auth_header(coord))
    await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(coord),
        json={
            "items": [
                {
                    "client_uuid": "uuid-portal-stu1",
                    "exam_id": exam_id,
                    "station_id": st["id"],
                    "student_id": stu1.id,
                    "answers": {str(item_id): "par"},
                    "student_feedback": "Ótima postura acolhedora, aprofundar fatores protetores.",
                    "internal_note": "NOTA_INTERNA_SECRETA_BANCA",
                    "evaluated_at": datetime.now(UTC).isoformat(),
                }
            ]
        },
    )
    await client.post(f"/api/v1/exams/{exam_id}/close", headers=_auth_header(coord))

    # 4. Trava contra vazamento: antes de publicar, estudante nao ve nada!
    assert (
        await client.get("/api/v1/student/exams", headers=_auth_header(stu1))
    ).json() == []
    assert (
        await client.get(f"/api/v1/student/exams/{exam_id}", headers=_auth_header(stu1))
    ).status_code == 403

    # 5. Publica resultados e verifica envio de e-mail + portal do estudante
    pub_resp = await client.post(
        f"/api/v1/exams/{exam_id}/publish",
        headers=_auth_header(coord),
    )
    assert pub_resp.status_code == 200
    assert pub_resp.json()["status"] == "PUBLISHED"
    assert pub_resp.json()["notified_count"] == 1
    assert len(sent_notifications) == 1
    assert sent_notifications[0]["email"] == "maria.f@icen.ufpa.br"

    # Estudante inscrito consulta lista e boletim detalhado
    stu_list = (
        await client.get("/api/v1/student/exams", headers=_auth_header(stu1))
    ).json()
    assert len(stu_list) == 1
    assert stu_list[0]["final_grade"] == 5.0

    bulletin_resp = await client.get(
        f"/api/v1/student/exams/{exam_id}", headers=_auth_header(stu1)
    )
    assert bulletin_resp.status_code == 200
    bulletin = bulletin_resp.json()
    assert bulletin["final_grade"] == 5.0
    assert (
        bulletin["stations"][0]["student_feedback"]
        == "Ótima postura acolhedora, aprofundar fatores protetores."
    )
    # Garante que nota interna NUNCA vaza para o estudante
    assert "NOTA_INTERNA_SECRETA_BANCA" not in json.dumps(bulletin)

    mirror_item = bulletin["stations"][0]["blocks"][0]["items"][0]
    assert mirror_item["expected_label"] == "Satisfatório"
    assert mirror_item["selected_label"] == "Parcial"
    assert mirror_item["selected_points"] == 0.5

    # Estudante nao inscrito continua bloqueado
    assert (
        await client.get(f"/api/v1/student/exams/{exam_id}", headers=_auth_header(stu_other))
    ).status_code == 403

    # 6. Ocultar resultados volta para CLOSED e bloqueia estudante novamente
    unpub_resp = await client.post(
        f"/api/v1/exams/{exam_id}/unpublish", headers=_auth_header(coord)
    )
    assert unpub_resp.status_code == 200
    assert (
        await client.get(f"/api/v1/student/exams/{exam_id}", headers=_auth_header(stu1))
    ).status_code == 403
