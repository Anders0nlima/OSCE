import asyncio
from datetime import UTC, datetime
import io

from httpx import ASGITransport, AsyncClient
import openpyxl
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.evaluation import Evaluation
from app.models.user import User, UserRole


def _auth_header(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.mark.asyncio
async def test_station_bank_clone_excel_import_and_nde_reports(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    admin = User(name="Direcao NDE", email="nde@famed.ufpa.br", role=UserRole.ADMIN)
    prof = User(name="Docente", email="doc@famed.ufpa.br", role=UserRole.PROFESSOR)
    stu1 = User(name="Aluno Um", email="a1@icen.ufpa.br", registration_number="2026501", role=UserRole.STUDENT)
    stu2 = User(name="Aluno Dois", email="a2@icen.ufpa.br", registration_number="2026502", role=UserRole.STUDENT)
    db_session.add_all([admin, prof, stu1, stu2])
    await db_session.commit()

    # 1. Cria OSCE 1 (2026.1) com Estacao + Anexo + Checklist
    exam1 = (
        await client.post(
            "/api/v1/exams",
            headers=_auth_header(prof),
            json={
                "title": "OSCE MD11 26.1",
                "academic_term": "2026.1",
                "discipline": "MD11",
                "shift": "MANHA",
            },
        )
    ).json()
    await client.post(
        f"/api/v1/exams/{exam1['id']}/staff",
        headers=_auth_header(prof),
        json={"user_id": prof.id, "staff_role": "COORDINATOR", "assigned_station_number": 1},
    )
    await client.post(
        f"/api/v1/exams/{exam1['id']}/students",
        headers=_auth_header(prof),
        json={"user_ids": [stu1.id, stu2.id]},
    )

    st1 = (
        await client.post(
            f"/api/v1/exams/{exam1['id']}/stations",
            headers=_auth_header(prof),
            json={
                "station_number": 1,
                "title": "Dor Torácica — IAM",
                "major_area": "Urgência e Emergência",
                "system_name": "Cardio",
                "competency": "Diagnóstico",
                "scenario": "UPA",
                "clinical_case": "IAMCSST",
            },
        )
    ).json()

    st1 = (
        await client.put(
            f"/api/v1/stations/{st1['id']}/checklist",
            headers=_auth_header(prof),
            json={
                "blocks": [
                    {
                        "title": "Conduta",
                        "items": [
                            {
                                "prompt": "Solicitou ECG 12 derivações?",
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
    item_id = st1["checklist_blocks"][0]["items"][0]["id"]

    att = (
        await client.post(
            f"/api/v1/stations/{st1['id']}/attachments",
            headers=_auth_header(prof),
            data={"label": "ECG"},
            files={"file": ("ecg.png", b"\x89PNG\r\n\x1a\n", "image/png")},
        )
    ).json()

    # Avalia stu1 (0.0) e stu2 (1.0) no OSCE 1
    await client.post(f"/api/v1/exams/{exam1['id']}/open", headers=_auth_header(prof))
    await client.post(
        "/api/v1/evaluations/sync",
        headers=_auth_header(prof),
        json={
            "items": [
                {
                    "client_uuid": "uuid-nde-1",
                    "exam_id": exam1["id"],
                    "station_id": st1["id"],
                    "student_id": stu1.id,
                    "answers": {str(item_id): "n"},
                    "evaluated_at": datetime.now(UTC).isoformat(),
                },
                {
                    "client_uuid": "uuid-nde-2",
                    "exam_id": exam1["id"],
                    "station_id": st1["id"],
                    "student_id": stu2.id,
                    "answers": {str(item_id): "s"},
                    "evaluated_at": datetime.now(UTC).isoformat(),
                },
            ]
        },
    )

    # 2. Cria OSCE 2 (2026.2) e clona estacao do Banco de Estacoes
    exam2 = (
        await client.post(
            "/api/v1/exams",
            headers=_auth_header(prof),
            json={
                "title": "OSCE MD11 26.2",
                "academic_term": "2026.2",
                "discipline": "MD11",
                "shift": "MANHA",
            },
        )
    ).json()

    bank_resp = (
        await client.get(
            "/api/v1/station-bank?major_area=Urg%C3%AAncia%20e%20Emerg%C3%AAncia",
            headers=_auth_header(prof),
        )
    ).json()
    assert len(bank_resp["items"]) == 1
    assert bank_resp["items"][0]["station_id"] == st1["id"]

    cloned = await client.post(
        f"/api/v1/exams/{exam2['id']}/stations/clone-from/{st1['id']}",
        headers=_auth_header(prof),
    )
    assert cloned.status_code == 201
    cloned_data = cloned.json()
    assert cloned_data["title"] == "Dor Torácica — IAM"
    assert cloned_data["max_score"] == 1.0
    assert len(cloned_data["attachments"]) == 1
    assert cloned_data["attachments"][0]["id"] != att["id"]

    # Deletar anexo no clone nao afeta o anexo da prova antiga!
    await client.delete(
        f"/api/v1/stations/{cloned_data['id']}/attachments/{cloned_data['attachments'][0]['id']}",
        headers=_auth_header(prof),
    )
    orig_dl = await client.get(
        f"/api/v1/stations/{st1['id']}/attachments/{att['id']}/file",
        headers=_auth_header(prof),
    )
    assert orig_dl.status_code == 200

    # 3. Baixa template e importa nova estacao via Excel no OSCE 2
    tpl_resp = await client.get(
        "/api/v1/station-bank/import-template", headers=_auth_header(prof)
    )
    assert tpl_resp.status_code == 200

    imp_station = await client.post(
        f"/api/v1/exams/{exam2['id']}/stations/import-excel",
        headers=_auth_header(prof),
        files={
            "file": (
                "modelo_estacao.xlsx",
                tpl_resp.content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert imp_station.status_code == 201
    imp_data = imp_station.json()
    assert imp_data["station_number"] == 2
    assert imp_data["max_score"] == 0.6
    assert len(imp_data["checklist_blocks"]) == 2

    # 4. Painel Institucional (Direcao/NDE) - bloqueado para professor comum, liberado para ADMIN
    assert (
        await client.get("/api/v1/institutional/overview", headers=_auth_header(prof))
    ).status_code == 403

    nde_resp = await client.get(
        "/api/v1/institutional/overview", headers=_auth_header(admin)
    )
    assert nde_resp.status_code == 200
    nde = nde_resp.json()
    assert nde["total_exams"] == 2
    assert nde["total_evaluations"] == 2
    assert nde["by_major_area"][0]["label"] == "Urgência e Emergência"
    assert nde["by_major_area"][0]["average_percentage"] == 50.0
    assert nde["difficult_items"][0]["average_percentage"] == 50.0

    nde_xlsx = await client.get(
        "/api/v1/institutional/report-excel", headers=_auth_header(admin)
    )
    assert nde_xlsx.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(nde_xlsx.content))
    assert wb.sheetnames == [
        "Resumo por Prova",
        "Areas e Competencias",
        "Dificuldades Recorrentes",
    ]
    wb.close()


@pytest.mark.asyncio
async def test_concurrent_evaluators_sync_load(tmp_path) -> None:
    """Simula 15 avaliadores sincronizando avaliacoes concorrentemente sem perda ou duplicidade."""
    db_file = tmp_path / "concurrent_load.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    async def override_get_db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with session_factory() as seed_db:
            coord = User(name="Coord", email="c@famed.ufpa.br", role=UserRole.PROFESSOR)
            evaluators = [
                User(name=f"Eval {i}", email=f"ev{i}@famed.ufpa.br", role=UserRole.PROFESSOR)
                for i in range(1, 6)
            ]
            students = [
                User(
                    name=f"Aluno {j}",
                    email=f"al{j}@icen.ufpa.br",
                    registration_number=f"202680{j}",
                    role=UserRole.STUDENT,
                )
                for j in range(1, 4)
            ]
            seed_db.add_all([coord, *evaluators, *students])
            await seed_db.commit()
            for u in [coord, *evaluators, *students]:
                await seed_db.refresh(u)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as ac:
            exam = (
                await ac.post(
                    "/api/v1/exams",
                    headers=_auth_header(coord),
                    json={
                        "title": "OSCE Carga",
                        "academic_term": "2026.1",
                        "discipline": "MD11",
                        "shift": "MANHA",
                    },
                )
            ).json()

            await ac.post(
                f"/api/v1/exams/{exam['id']}/students",
                headers=_auth_header(coord),
                json={"user_ids": [s.id for s in students]},
            )

            stations = []
            for idx, ev_user in enumerate(evaluators, start=1):
                await ac.post(
                    f"/api/v1/exams/{exam['id']}/staff",
                    headers=_auth_header(coord),
                    json={
                        "user_id": ev_user.id,
                        "staff_role": "EVALUATOR",
                        "assigned_station_number": idx,
                    },
                )
                st = (
                    await ac.post(
                        f"/api/v1/exams/{exam['id']}/stations",
                        headers=_auth_header(coord),
                        json={"station_number": idx, "title": f"Estação {idx}"},
                    )
                ).json()
                st = (
                    await ac.put(
                        f"/api/v1/stations/{st['id']}/checklist",
                        headers=_auth_header(coord),
                        json={
                            "blocks": [
                                {
                                    "title": "B1",
                                    "items": [
                                        {
                                            "prompt": "Q1",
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
                stations.append(st)

            await ac.post(f"/api/v1/exams/{exam['id']}/open", headers=_auth_header(coord))

            # 5 estacoes x 3 alunos = 15 requisicoes concorrentes simultaneas
            tasks = []
            for ev_user, st in zip(evaluators, stations):
                item_id = st["checklist_blocks"][0]["items"][0]["id"]
                for stu in students:
                    tasks.append(
                        ac.post(
                            "/api/v1/evaluations/sync",
                            headers=_auth_header(ev_user),
                            json={
                                "items": [
                                    {
                                        "client_uuid": f"load-{st['id']}-{stu.id}",
                                        "exam_id": exam["id"],
                                        "station_id": st["id"],
                                        "student_id": stu.id,
                                        "answers": {str(item_id): "s"},
                                        "evaluated_at": datetime.now(UTC).isoformat(),
                                    }
                                ]
                            },
                        )
                    )

            responses = await asyncio.gather(*tasks)
            for resp in responses:
                assert resp.status_code == 200
                assert resp.json()["results"][0]["status"] == "synced"

        async with session_factory() as check_db:
            total = (await check_db.execute(select(func.count(Evaluation.id)))).scalar_one()
            assert total == 15
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
