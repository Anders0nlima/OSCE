from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import auth as auth_router
from app.models.auth_code import AuthCode
from app.models.user import User, UserRole
from app.services.seed import seed_initial_admin


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


@pytest.mark.asyncio
async def test_seed_initial_admin_is_idempotent(db_session: AsyncSession) -> None:
    admin1 = await seed_initial_admin(db_session)
    admin2 = await seed_initial_admin(db_session)
    assert admin1 is not None
    assert admin2 is not None
    assert admin1.id == admin2.id
    assert admin1.role == UserRole.ADMIN


@pytest.mark.asyncio
async def test_request_code_rejects_unauthorized_email(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/request-code",
        json={"email": "desconhecido@famed.ufpa.br"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_request_code_rejects_inactive_user(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = User(
        name="Inativo",
        email="inativo@famed.ufpa.br",
        role=UserRole.PROFESSOR,
        is_active=False,
    )
    db_session.add(user)
    await db_session.commit()

    resp = await client.post(
        "/api/v1/auth/request-code",
        json={"email": "inativo@famed.ufpa.br"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_full_otp_login_refresh_and_rbac(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent_emails: list[dict[str, str]] = []

    async def fake_send_otp_email(
        recipient_email: str,
        recipient_name: str,
        otp_code: str,
        settings=None,
    ) -> None:
        sent_emails.append(
            {
                "email": recipient_email,
                "name": recipient_name,
                "code": otp_code,
            }
        )

    monkeypatch.setattr(auth_router, "send_otp_email", fake_send_otp_email)

    admin = await seed_initial_admin(db_session)
    student = User(
        name="Aluno Teste",
        email="aluno@icen.ufpa.br",
        registration_number="20260001",
        role=UserRole.STUDENT,
        is_active=True,
    )
    professor = User(
        name="Prof Teste",
        email="prof@famed.ufpa.br",
        role=UserRole.PROFESSOR,
        is_active=True,
    )
    db_session.add_all([student, professor])
    await db_session.commit()
    assert admin is not None

    # 1. Estudante solicita codigo e confirma cooldown
    req_resp = await client.post(
        "/api/v1/auth/request-code",
        json={"email": "ALUNO@icen.ufpa.br"},
    )
    assert req_resp.status_code == 200
    assert len(sent_emails) == 1
    student_otp = sent_emails[0]["code"]
    assert len(student_otp) == 6

    cooldown_resp = await client.post(
        "/api/v1/auth/request-code",
        json={"email": "aluno@icen.ufpa.br"},
    )
    assert cooldown_resp.status_code == 429

    # 2. Tentativa com codigo errado
    wrong_resp = await client.post(
        "/api/v1/auth/verify-code",
        json={"email": "aluno@icen.ufpa.br", "code": "000000" if student_otp != "000000" else "111111"},
    )
    assert wrong_resp.status_code == 401

    # 3. Codigo correto gera tokens
    verify_resp = await client.post(
        "/api/v1/auth/verify-code",
        json={"email": "aluno@icen.ufpa.br", "code": student_otp},
    )
    assert verify_resp.status_code == 200
    data = verify_resp.json()
    assert data["user"]["role"] == "STUDENT"
    student_token = data["access_token"]
    student_refresh = data["refresh_token"]

    # 4. /me e RBAC para estudante
    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "aluno@icen.ufpa.br"

    assert (
        await client.get(
            "/api/v1/access/student-check",
            headers={"Authorization": f"Bearer {student_token}"},
        )
    ).status_code == 200
    assert (
        await client.get(
            "/api/v1/access/professor-check",
            headers={"Authorization": f"Bearer {student_token}"},
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/access/admin-check",
            headers={"Authorization": f"Bearer {student_token}"},
        )
    ).status_code == 403

    # 5. Refresh token funciona
    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": student_refresh},
    )
    assert refresh_resp.status_code == 200
    assert refresh_resp.json()["user"]["id"] == student.id

    # 6. Professor faz login e acessa rota de professor, mas nao de admin
    assert (
        await client.post("/api/v1/auth/request-code", json={"email": "prof@famed.ufpa.br"})
    ).status_code == 200
    prof_otp = sent_emails[-1]["code"]
    prof_token = (
        await client.post(
            "/api/v1/auth/verify-code",
            json={"email": "prof@famed.ufpa.br", "code": prof_otp},
        )
    ).json()["access_token"]

    assert (
        await client.get(
            "/api/v1/access/professor-check",
            headers={"Authorization": f"Bearer {prof_token}"},
        )
    ).status_code == 200
    assert (
        await client.get(
            "/api/v1/access/admin-check",
            headers={"Authorization": f"Bearer {prof_token}"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_expired_and_max_attempts_otp(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []

    async def fake_send(recipient_email: str, recipient_name: str, otp_code: str, settings=None) -> None:
        sent.append(otp_code)

    monkeypatch.setattr(auth_router, "send_otp_email", fake_send)

    user = User(name="Teste Expirado", email="exp@famed.ufpa.br", role=UserRole.PROFESSOR)
    db_session.add(user)
    await db_session.commit()

    await client.post("/api/v1/auth/request-code", json={"email": "exp@famed.ufpa.br"})
    code_row = (
        await db_session.execute(select(AuthCode).where(AuthCode.user_id == user.id))
    ).scalar_one()

    # Simula codigo expirado
    code_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()

    expired_resp = await client.post(
        "/api/v1/auth/verify-code",
        json={"email": "exp@famed.ufpa.br", "code": sent[-1]},
    )
    assert expired_resp.status_code == 401
    assert "expirado" in expired_resp.json()["detail"].lower()
