"""Survey System v1 routes (SURVEY_SYSTEM.md, Phase 1): user-facing endpoints
to fetch pending surveys and submit a response, plus admin-only endpoints to
create/list/toggle surveys and view per-question stats. Response identity is
per-HOUSEHOLD (one response row per survey/household/question) - not per
household member. Admin gating reuses _is_admin() (env-var ADMIN_EMAIL
check, no is_admin DB column exists) exactly like admin_routes.py. Write
access for the user-facing submit endpoint reuses acting_role_can_edit()
(the same helper household_routes.py/menu routes use to block 'viewer'-role
members from making changes) rather than a new role check.
"""

from flask import jsonify, request, session, render_template, redirect, url_for

from deployment.app_core import (
    current_household_id,
    acting_role_can_edit,
    _is_admin,
    logger,
)


def register(bp):
    # ── Admin page ──────────────────────────────────────────────────────

    @bp.route("/admin/surveys")
    def survey_admin_page():
        if not _is_admin():
            return redirect(url_for("dashboard"))
        return render_template("survey_admin.html")

    # ── User endpoints ──────────────────────────────────────────────────

    @bp.route("/api/my-surveys", methods=["GET"])
    def my_surveys():
        if not session.get("user_id"):
            return jsonify({"error": "Login required"}), 401

        """Enabled surveys the current household hasn't answered yet, with
        full question/option data for rendering the modal.

        No "still mid profile-selection" guard here: that's handled entirely
        client-side by base.html's hide_survey_modal flag, which keeps
        survey-modal.js (the only caller of this endpoint) off the
        profile-picker page. There's no reliable session signal to
        replicate that server-side - active_profile_id is only ever set
        when a profile-type member is picked; a household owner logging in
        directly (or the owner explicitly choosing "Owner" from the picker
        itself, which pops active_profile_id right back off) never gets it
        set, and is not "mid-picker". Household responses are attributed
        per-household anyway (see module docstring), not per-member, so no
        specific active identity is even needed to record one."""
        household_id = current_household_id()
        if not household_id:
            return jsonify({"surveys": []})

        from database.database import SessionLocal
        from database.models import Survey, SurveyResponse

        db = SessionLocal()
        try:
            answered_survey_ids = {
                row[0]
                for row in db.query(SurveyResponse.survey_id)
                .filter(SurveyResponse.household_id == household_id)
                .distinct()
                .all()
            }

            surveys = (
                db.query(Survey)
                .filter(Survey.enabled.is_(True))
                .order_by(Survey.created_at.desc())
                .all()
            )

            pending = [s for s in surveys if s.id not in answered_survey_ids]

            result = []
            for s in pending:
                questions = []
                for q in s.questions:
                    questions.append(
                        {
                            "id": q.id,
                            "question_text": q.question_text,
                            "question_type": q.question_type,
                            "required": q.required,
                            "options": [
                                {"id": o.id, "label": o.label} for o in q.options
                            ],
                        }
                    )
                result.append(
                    {
                        "id": s.id,
                        "name": s.name,
                        "description": s.description,
                        "questions": questions,
                    }
                )

            return jsonify({"surveys": result})
        finally:
            db.close()

    @bp.route("/api/survey-response", methods=["POST"])
    def submit_survey_response():
        """Submit responses for a survey. Only household members with
        write access (owner/co-owner/editor - see acting_role_can_edit())
        may submit; read-only ('viewer') members are rejected."""
        if not session.get("user_id"):
            return jsonify({"error": "Login required"}), 401

        household_id = current_household_id()
        if not household_id:
            return jsonify({"error": "No household selected"}), 400

        if not acting_role_can_edit():
            return jsonify({"error": "Permission denied"}), 403

        data = request.get_json(silent=True) or {}
        survey_id = data.get("survey_id")
        responses = data.get("responses")

        if not survey_id or not isinstance(responses, list) or not responses:
            return jsonify({"error": "Invalid request"}), 400

        from database.database import SessionLocal
        from database.models import Survey, SurveyResponse

        db = SessionLocal()
        try:
            survey = (
                db.query(Survey)
                .filter(Survey.id == survey_id, Survey.enabled.is_(True))
                .first()
            )
            if not survey:
                return jsonify({"error": "Survey not found"}), 404

            question_ids = {q.id for q in survey.questions}

            # Refuse to (partially) write anything if any question_id in the
            # payload doesn't actually belong to this survey.
            for item in responses:
                if item.get("question_id") not in question_ids:
                    return jsonify({"error": "Invalid question"}), 400

            # Already answered? (UNIQUE constraint would catch this too, but
            # checking first gives a clean error instead of a raw DB error.)
            already_answered = (
                db.query(SurveyResponse)
                .filter(
                    SurveyResponse.survey_id == survey_id,
                    SurveyResponse.household_id == household_id,
                    SurveyResponse.question_id.in_(question_ids),
                )
                .first()
            )
            if already_answered:
                return jsonify({"error": "Survey already answered"}), 400

            for item in responses:
                db.add(
                    SurveyResponse(
                        survey_id=survey_id,
                        household_id=household_id,
                        question_id=item.get("question_id"),
                        answer_value=item.get("answer_value"),
                        answer_text=item.get("answer_text"),
                    )
                )
            db.commit()
            return jsonify({"success": True, "message": "Takk for dine svar!"})
        except Exception as e:
            db.rollback()
            logger.error(f"Error submitting survey response: {e}")
            return jsonify({"error": "Could not save response"}), 400
        finally:
            db.close()

    # ── Admin endpoints ─────────────────────────────────────────────────

    @bp.route("/api/admin/surveys", methods=["GET"])
    def admin_list_surveys():
        if not _is_admin():
            return jsonify({"error": "Forbidden"}), 403

        from database.database import SessionLocal
        from database.models import Survey, SurveyResponse

        db = SessionLocal()
        try:
            surveys = db.query(Survey).order_by(Survey.created_at.desc()).all()
            result = []
            for s in surveys:
                response_count = (
                    db.query(SurveyResponse.household_id)
                    .filter(SurveyResponse.survey_id == s.id)
                    .distinct()
                    .count()
                )
                result.append(
                    {
                        "id": s.id,
                        "name": s.name,
                        "description": s.description,
                        "enabled": s.enabled,
                        "total_responses": response_count,
                        "question_count": len(s.questions),
                        "created_at": (
                            s.created_at.isoformat() if s.created_at else None
                        ),
                    }
                )
            return jsonify({"surveys": result})
        finally:
            db.close()

    @bp.route("/api/admin/surveys", methods=["POST"])
    def admin_create_survey():
        if not _is_admin():
            return jsonify({"error": "Forbidden"}), 403

        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        description = data.get("description") or None
        questions = data.get("questions") or []

        if not name:
            return jsonify({"error": "Survey name is required"}), 400
        if not questions:
            return jsonify({"error": "At least one question is required"}), 400

        from database.database import SessionLocal
        from database.models import Survey, SurveyQuestion, SurveyOption

        db = SessionLocal()
        try:
            survey = Survey(
                name=name,
                description=description,
                enabled=bool(data.get("enabled", False)),
                created_by_user_id=session.get("user_id"),
            )
            db.add(survey)
            db.flush()  # assign survey.id before building children

            for idx, q in enumerate(questions):
                question_text = (q.get("question_text") or "").strip()
                question_type = q.get("question_type") or "radio"
                if not question_text:
                    continue
                if question_type not in ("radio", "text"):
                    question_type = "radio"

                question = SurveyQuestion(
                    survey_id=survey.id,
                    question_text=question_text,
                    question_type=question_type,
                    required=bool(q.get("required", True)),
                    display_order=q.get("display_order", idx),
                )
                db.add(question)
                db.flush()

                if question_type == "radio":
                    for opt_idx, opt_label in enumerate(q.get("options") or []):
                        label = (opt_label or "").strip()
                        if not label:
                            continue
                        db.add(
                            SurveyOption(
                                question_id=question.id,
                                label=label,
                                display_order=opt_idx,
                            )
                        )

            db.commit()
            logger.info(f"Admin created survey '{name}' ({survey.id})")
            return jsonify({"success": True, "id": survey.id})
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating survey: {e}")
            return jsonify({"error": "Could not create survey"}), 400
        finally:
            db.close()

    @bp.route("/api/admin/surveys/<survey_id>", methods=["PUT"])
    def admin_update_survey(survey_id):
        """Enable/disable toggle."""
        if not _is_admin():
            return jsonify({"error": "Forbidden"}), 403

        data = request.get_json(silent=True) or {}
        if "enabled" not in data:
            return jsonify({"error": "Missing 'enabled'"}), 400

        from database.database import SessionLocal
        from database.models import Survey

        db = SessionLocal()
        try:
            survey = db.query(Survey).filter(Survey.id == survey_id).first()
            if not survey:
                return jsonify({"error": "Survey not found"}), 404
            survey.enabled = bool(data.get("enabled"))
            db.commit()
            return jsonify({"success": True, "enabled": survey.enabled})
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating survey {survey_id}: {e}")
            return jsonify({"error": "Could not update survey"}), 400
        finally:
            db.close()

    @bp.route("/api/admin/surveys/<survey_id>/stats", methods=["GET"])
    def admin_survey_stats(survey_id):
        if not _is_admin():
            return jsonify({"error": "Forbidden"}), 403

        from database.database import SessionLocal
        from database.models import Survey, SurveyResponse

        db = SessionLocal()
        try:
            survey = db.query(Survey).filter(Survey.id == survey_id).first()
            if not survey:
                return jsonify({"error": "Survey not found"}), 404

            total_households = (
                db.query(SurveyResponse.household_id)
                .filter(SurveyResponse.survey_id == survey_id)
                .distinct()
                .count()
            )

            questions_out = []
            for q in survey.questions:
                answers = (
                    db.query(SurveyResponse)
                    .filter(SurveyResponse.question_id == q.id)
                    .all()
                )
                if q.question_type == "text":
                    texts = [a.answer_text for a in answers if a.answer_text]
                    questions_out.append(
                        {
                            "question_id": q.id,
                            "question_text": q.question_text,
                            "type": "text",
                            "response_count": len(texts),
                            "responses": texts,
                        }
                    )
                else:
                    counts = {}
                    for a in answers:
                        if a.answer_value:
                            counts[a.answer_value] = counts.get(a.answer_value, 0) + 1
                    answered_total = sum(counts.values())
                    breakdown = []
                    for opt in q.options:
                        count = counts.get(opt.label, 0)
                        pct = (
                            round((count / answered_total) * 100)
                            if answered_total
                            else 0
                        )
                        breakdown.append(
                            {"label": opt.label, "count": count, "percentage": pct}
                        )
                    # survey-modal.js's radio-comment textarea (renderQuestion,
                    # frontend/static/survey-modal.js) stores its free-text
                    # value as answer_text on the SAME response row as the
                    # radio question's answer_value - not as a separate
                    # question. The breakdown above only aggregates
                    # answer_value, which silently dropped every one of those
                    # optional comments from the admin results view. Surface
                    # them the same way text-type questions do above.
                    comments = [a.answer_text for a in answers if a.answer_text]
                    questions_out.append(
                        {
                            "question_id": q.id,
                            "question_text": q.question_text,
                            "type": "radio",
                            "responses": breakdown,
                            "comments": comments,
                        }
                    )

            return jsonify(
                {
                    "survey_id": survey.id,
                    "name": survey.name,
                    "total_responses": total_households,
                    "questions": questions_out,
                }
            )
        finally:
            db.close()
