"""Survey System v1 tests (SURVEY_SYSTEM.md, Phase 1): models, role-gating
on /api/survey-response (editor/owner can submit, viewer cannot), the
UNIQUE constraint preventing a household from answering the same question
twice, and admin-only gating on /api/admin/surveys* (reuses _is_admin(),
matched against ADMIN_EMAIL - not a DB column)."""

import pytest
from core.auth_helpers import create_user, confirm_email
from core.household_helpers import create_household, add_household_member, create_profile


@pytest.fixture
def owner_session(client):
    _, user, _ = create_user("survey-owner@example.com", "SurveyOwner123")
    confirm_email(user.email_confirmation_token)
    _, household, household_id = create_household(str(user.id), "Survey Test Household")

    with client.session_transaction() as sess:
        sess["user_id"] = str(user.id)
        sess["user_email"] = user.email
        sess["auth_type"] = "local"
        sess["current_household_id"] = household_id

    return user, household_id


@pytest.fixture
def viewer_session(client, owner_session):
    owner, household_id = owner_session
    _, viewer_user, _ = create_user("survey-viewer@example.com", "SurveyViewer123")
    confirm_email(viewer_user.email_confirmation_token)
    add_household_member(household_id, viewer_user.email, "viewer")

    with client.session_transaction() as sess:
        sess["user_id"] = str(viewer_user.id)
        sess["user_email"] = viewer_user.email
        sess["auth_type"] = "local"
        sess["current_household_id"] = household_id

    return viewer_user, household_id


@pytest.fixture
def editor_session(client, owner_session):
    owner, household_id = owner_session
    _, editor_user, _ = create_user("survey-editor@example.com", "SurveyEditor123")
    confirm_email(editor_user.email_confirmation_token)
    add_household_member(household_id, editor_user.email, "editor")

    with client.session_transaction() as sess:
        sess["user_id"] = str(editor_user.id)
        sess["user_email"] = editor_user.email
        sess["auth_type"] = "local"
        sess["current_household_id"] = household_id

    return editor_user, household_id


@pytest.fixture
def admin_session(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")
    _, user, _ = create_user("admin@example.com", "AdminPass123")
    confirm_email(user.email_confirmation_token)

    with client.session_transaction() as sess:
        sess["user_id"] = str(user.id)
        sess["user_email"] = user.email
        sess["auth_type"] = "local"

    return user


def _create_survey_via_db(name="Pris Feedback", enabled=True):
    from database.database import SessionLocal
    from database.models import Survey, SurveyQuestion, SurveyOption

    db = SessionLocal()
    try:
        survey = Survey(name=name, description="Test survey", enabled=enabled)
        db.add(survey)
        db.flush()

        q1 = SurveyQuestion(
            survey_id=survey.id,
            question_text="Ville du betalt 69 kr/mnd?",
            question_type="radio",
            required=True,
            display_order=0,
        )
        db.add(q1)
        db.flush()
        db.add(SurveyOption(question_id=q1.id, label="Ja", display_order=0))
        db.add(SurveyOption(question_id=q1.id, label="Nei", display_order=1))

        q2 = SurveyQuestion(
            survey_id=survey.id,
            question_text="Kommentarer?",
            question_type="text",
            required=False,
            display_order=1,
        )
        db.add(q2)
        db.flush()

        db.commit()
        return survey.id, q1.id, q2.id
    finally:
        db.close()


class TestModels:
    def test_create_survey_with_questions_and_options(self):
        survey_id, q1_id, q2_id = _create_survey_via_db()

        from database.database import SessionLocal
        from database.models import Survey

        db = SessionLocal()
        try:
            survey = db.query(Survey).filter(Survey.id == survey_id).first()
            assert survey is not None
            assert survey.name == "Pris Feedback"
            assert len(survey.questions) == 2
            radio_q = [q for q in survey.questions if q.question_type == "radio"][0]
            assert len(radio_q.options) == 2
        finally:
            db.close()

    def test_survey_response_repr_and_relationships(self, owner_session):
        owner, household_id = owner_session
        survey_id, q1_id, _ = _create_survey_via_db()

        from database.database import SessionLocal
        from database.models import SurveyResponse

        db = SessionLocal()
        try:
            resp = SurveyResponse(
                survey_id=survey_id,
                household_id=household_id,
                question_id=q1_id,
                answer_value="Ja",
            )
            db.add(resp)
            db.commit()
            assert resp.id is not None
            assert "SurveyResponse" in repr(resp)
        finally:
            db.close()


class TestMySurveys:
    def test_lists_enabled_unanswered_survey(self, client, owner_session):
        _create_survey_via_db()
        resp = client.get("/api/my-surveys")
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data["surveys"]) == 1
        assert data["surveys"][0]["name"] == "Pris Feedback"
        assert len(data["surveys"][0]["questions"]) == 2

    def test_disabled_survey_not_listed(self, client, owner_session):
        _create_survey_via_db(enabled=False)
        resp = client.get("/api/my-surveys")
        data = resp.get_json()
        assert len(data["surveys"]) == 0

    def test_requires_login(self, client):
        resp = client.get("/api/my-surveys")
        assert resp.status_code in (302, 401)

    def test_owner_gets_surveys_when_household_has_profiles(
        self, client, owner_session
    ):
        """Regression test: an owner (direct email/password login, not a
        profile) must still see pending surveys even when their household
        has profile-type members configured (e.g. a kid profile). A prior
        fix incorrectly conflated "active_profile_id is unset" with "still
        on the profile-picker screen" - but active_profile_id is NEVER set
        for an owner logged in directly (see auth_routes.py's login route,
        which pops it), so that heuristic blocked owners entirely whenever
        their household had any profile members, even though the owner is
        fully authenticated and a legitimate survey respondent."""
        owner, household_id = owner_session
        _create_survey_via_db()
        create_profile(household_id, "Kid", role="viewer")

        resp = client.get("/api/my-surveys")
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data["surveys"]) == 1
        assert data["surveys"][0]["name"] == "Pris Feedback"

    def test_pending_when_active_profile_set(self, client, owner_session):
        """Once active_profile_id is set (a profile was picked), pending
        surveys should show again even though the household has profiles."""
        owner, household_id = owner_session
        _create_survey_via_db()
        _, _, member_id = create_profile(household_id, "Kid", role="viewer")

        with client.session_transaction() as sess:
            sess["active_profile_id"] = str(member_id)

        resp = client.get("/api/my-surveys")
        assert resp.status_code == 200
        assert len(resp.get_json()["surveys"]) == 1


class TestSubmitResponse:
    def test_owner_can_submit(self, client, owner_session):
        survey_id, q1_id, q2_id = _create_survey_via_db()
        resp = client.post(
            "/api/survey-response",
            json={
                "survey_id": survey_id,
                "responses": [
                    {"question_id": q1_id, "answer_value": "Ja"},
                    {"question_id": q2_id, "answer_text": "Bra pris"},
                ],
            },
        )
        assert resp.status_code == 200
        assert resp.get_json()["success"] is True

    def test_editor_can_submit(self, client, editor_session):
        survey_id, q1_id, _ = _create_survey_via_db()
        resp = client.post(
            "/api/survey-response",
            json={
                "survey_id": survey_id,
                "responses": [{"question_id": q1_id, "answer_value": "Ja"}],
            },
        )
        assert resp.status_code == 200

    def test_viewer_cannot_submit(self, client, viewer_session):
        survey_id, q1_id, _ = _create_survey_via_db()
        resp = client.post(
            "/api/survey-response",
            json={
                "survey_id": survey_id,
                "responses": [{"question_id": q1_id, "answer_value": "Ja"}],
            },
        )
        assert resp.status_code == 403

        from database.database import SessionLocal
        from database.models import SurveyResponse

        db = SessionLocal()
        try:
            assert (
                db.query(SurveyResponse)
                .filter(SurveyResponse.survey_id == survey_id)
                .count()
                == 0
            )
        finally:
            db.close()

    def test_viewer_profile_cannot_submit(self, client, owner_session):
        """Same rejection as test_viewer_cannot_submit, but for a viewer
        PROFILE (is_profile=True, no login of its own, selected via
        active_profile_id in the SAME owner session) rather than a viewer
        with its own separate account/login - this is the actual path a
        family member picked from the profile picker goes through (see
        household_routes.py's select_profile()), and is worth covering
        separately since it exercises acting_role_can_edit()'s
        active_profile_id branch instead of its account-role branch."""
        owner, household_id = owner_session
        survey_id, q1_id, _ = _create_survey_via_db()
        _, _, member_id = create_profile(household_id, "Kid", role="viewer")

        with client.session_transaction() as sess:
            sess["active_profile_id"] = str(member_id)

        resp = client.post(
            "/api/survey-response",
            json={
                "survey_id": survey_id,
                "responses": [{"question_id": q1_id, "answer_value": "Ja"}],
            },
        )
        assert resp.status_code == 403

        from database.database import SessionLocal
        from database.models import SurveyResponse

        db = SessionLocal()
        try:
            assert (
                db.query(SurveyResponse)
                .filter(SurveyResponse.survey_id == survey_id)
                .count()
                == 0
            )
        finally:
            db.close()

    def test_cannot_answer_same_question_twice(self, client, owner_session):
        survey_id, q1_id, _ = _create_survey_via_db()
        payload = {
            "survey_id": survey_id,
            "responses": [{"question_id": q1_id, "answer_value": "Ja"}],
        }
        first = client.post("/api/survey-response", json=payload)
        assert first.status_code == 200

        second = client.post("/api/survey-response", json=payload)
        assert second.status_code == 400

    def test_unique_constraint_enforced_at_db_level(self, owner_session):
        """Belt-and-suspenders: even bypassing the route's pre-check, the DB
        UNIQUE constraint itself must reject a duplicate (survey_id,
        household_id, question_id) row."""
        owner, household_id = owner_session
        survey_id, q1_id, _ = _create_survey_via_db()

        from database.database import SessionLocal
        from database.models import SurveyResponse
        from sqlalchemy.exc import IntegrityError

        db = SessionLocal()
        try:
            db.add(
                SurveyResponse(
                    survey_id=survey_id,
                    household_id=household_id,
                    question_id=q1_id,
                    answer_value="Ja",
                )
            )
            db.commit()

            db.add(
                SurveyResponse(
                    survey_id=survey_id,
                    household_id=household_id,
                    question_id=q1_id,
                    answer_value="Nei",
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
        finally:
            db.rollback()
            db.close()

    def test_disabled_survey_rejected(self, client, owner_session):
        survey_id, q1_id, _ = _create_survey_via_db(enabled=False)
        resp = client.post(
            "/api/survey-response",
            json={
                "survey_id": survey_id,
                "responses": [{"question_id": q1_id, "answer_value": "Ja"}],
            },
        )
        assert resp.status_code == 404


class TestAdminGating:
    def test_non_admin_rejected_from_list(self, client, owner_session):
        resp = client.get("/api/admin/surveys")
        assert resp.status_code == 403

    def test_non_admin_rejected_from_create(self, client, owner_session):
        resp = client.post(
            "/api/admin/surveys",
            json={"name": "Test", "questions": [{"question_text": "Q?", "question_type": "text"}]},
        )
        assert resp.status_code == 403

    def test_non_admin_rejected_from_toggle(self, client, owner_session):
        survey_id, _, _ = _create_survey_via_db()
        resp = client.put(f"/api/admin/surveys/{survey_id}", json={"enabled": False})
        assert resp.status_code == 403

    def test_non_admin_rejected_from_stats(self, client, owner_session):
        survey_id, _, _ = _create_survey_via_db()
        resp = client.get(f"/api/admin/surveys/{survey_id}/stats")
        assert resp.status_code == 403

    def test_admin_can_list_surveys(self, client, admin_session):
        _create_survey_via_db()
        resp = client.get("/api/admin/surveys")
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data["surveys"]) == 1


class TestAdminCreateAndStats:
    def test_admin_creates_survey_with_options(self, client, admin_session):
        resp = client.post(
            "/api/admin/surveys",
            json={
                "name": "NPS",
                "description": "How likely...",
                "enabled": True,
                "questions": [
                    {
                        "question_text": "Would you recommend us?",
                        "question_type": "radio",
                        "options": ["Yes", "Maybe", "No"],
                    },
                    {"question_text": "Why?", "question_type": "text", "required": False},
                ],
            },
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["success"] is True

        from database.database import SessionLocal
        from database.models import Survey

        db = SessionLocal()
        try:
            survey = db.query(Survey).filter(Survey.id == data["id"]).first()
            assert survey.enabled is True
            assert len(survey.questions) == 2
        finally:
            db.close()

    def test_admin_toggle_enabled(self, client, admin_session):
        survey_id, _, _ = _create_survey_via_db(enabled=True)
        resp = client.put(f"/api/admin/surveys/{survey_id}", json={"enabled": False})
        assert resp.status_code == 200
        assert resp.get_json()["enabled"] is False

    def test_admin_stats_breakdown(self, client, admin_session):
        """Uses a household created directly (not via owner_session) so the
        admin_session fixture's session_transaction write is the last one
        applied - session_transaction fixtures aren't composable when both
        set session state, since whichever fixture runs later wins."""
        survey_id, q1_id, q2_id = _create_survey_via_db()

        _, household_owner, household_id = create_household(
            str(admin_session.id), "Stats Test Household"
        )

        from database.database import SessionLocal
        from database.models import SurveyResponse

        db = SessionLocal()
        try:
            db.add(SurveyResponse(survey_id=survey_id, household_id=household_id, question_id=q1_id, answer_value="Ja"))
            db.add(SurveyResponse(survey_id=survey_id, household_id=household_id, question_id=q2_id, answer_text="Great!"))
            db.commit()
        finally:
            db.close()

        resp = client.get(f"/api/admin/surveys/{survey_id}/stats")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["total_responses"] == 1
        radio_q = [q for q in data["questions"] if q["type"] == "radio"][0]
        ja_entry = next(o for o in radio_q["responses"] if o["label"] == "Ja")
        assert ja_entry["count"] == 1
        assert ja_entry["percentage"] == 100
        text_q = [q for q in data["questions"] if q["type"] == "text"][0]
        assert "Great!" in text_q["responses"]

    def test_radio_comment_submitted_and_shown_in_stats(self, client, owner_session, monkeypatch):
        """Bug fix: survey-modal.js's optional 'radio-comment' textarea
        attaches its free-text value as answer_text on the SAME response
        row as the radio question's answer_value (not a separate question -
        see renderQuestion/collectResponses in survey-modal.js). The stats
        endpoint must surface that comment, not silently drop it.

        Submits as the owner session, then switches session state to admin
        for the stats call - session_transaction-based fixtures aren't
        composable (see test_admin_stats_breakdown's note above), so this
        mutates the session directly rather than pulling in admin_session."""
        owner, household_id = owner_session
        survey_id, q1_id, _ = _create_survey_via_db()

        submit = client.post(
            "/api/survey-response",
            json={
                "survey_id": survey_id,
                "responses": [
                    {"question_id": q1_id, "answer_value": "Ja", "answer_text": "Love it!"}
                ],
            },
        )
        assert submit.status_code == 200

        # Confirm it actually persisted on the response row.
        from database.database import SessionLocal
        from database.models import SurveyResponse

        db = SessionLocal()
        try:
            row = (
                db.query(SurveyResponse)
                .filter(SurveyResponse.survey_id == survey_id, SurveyResponse.question_id == q1_id)
                .first()
            )
            assert row.answer_value == "Ja"
            assert row.answer_text == "Love it!"
        finally:
            db.close()

        monkeypatch.setenv("ADMIN_EMAIL", owner.email)
        resp = client.get(f"/api/admin/surveys/{survey_id}/stats")
        assert resp.status_code == 200
        data = resp.get_json()
        radio_q = [q for q in data["questions"] if q["type"] == "radio"][0]
        assert "Love it!" in radio_q.get("comments", [])
