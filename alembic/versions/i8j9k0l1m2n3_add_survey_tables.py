"""Add survey tables (Phase 1)

Revision ID: i8j9k0l1m2n3
Revises: h7i8j9k0l1m2
Create Date: 2026-07-28

Adds the four Survey System v1 tables (see SURVEY_SYSTEM.md): surveys,
survey_questions, survey_options, survey_responses. Response identity is
per-household (one response row per survey/household/question), enforced by
a UNIQUE constraint on (survey_id, household_id, question_id) so a household
can't answer the same question twice.

This migration only creates empty tables - no survey data (e.g. "Pris
Feedback") is seeded here. Surveys are created at runtime via the admin UI
instead.
"""
from alembic import op
import sqlalchemy as sa

revision = "i8j9k0l1m2n3"
down_revision = "h7i8j9k0l1m2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "surveys",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_surveys_enabled", "surveys", ["enabled"])

    op.create_table(
        "survey_questions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("survey_id", sa.String(length=36), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(length=50), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "display_order", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.ForeignKeyConstraint(["survey_id"], ["surveys.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_survey_questions_survey_id", "survey_questions", ["survey_id"]
    )

    op.create_table(
        "survey_options",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("question_id", sa.String(length=36), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column(
            "display_order", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.ForeignKeyConstraint(["question_id"], ["survey_questions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_survey_options_question_id", "survey_options", ["question_id"]
    )

    op.create_table(
        "survey_responses",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("survey_id", sa.String(length=36), nullable=False),
        sa.Column("household_id", sa.String(length=36), nullable=False),
        sa.Column("question_id", sa.String(length=36), nullable=False),
        sa.Column("answer_value", sa.String(length=255), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["survey_id"], ["surveys.id"]),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"]),
        sa.ForeignKeyConstraint(["question_id"], ["survey_questions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "survey_id",
            "household_id",
            "question_id",
            name="uq_survey_response_household_question",
        ),
    )
    op.create_index(
        "ix_survey_responses_survey_id", "survey_responses", ["survey_id"]
    )
    op.create_index(
        "ix_survey_responses_household_id", "survey_responses", ["household_id"]
    )
    op.create_index(
        "ix_survey_responses_question_id", "survey_responses", ["question_id"]
    )


def downgrade():
    op.drop_index("ix_survey_responses_question_id", table_name="survey_responses")
    op.drop_index("ix_survey_responses_household_id", table_name="survey_responses")
    op.drop_index("ix_survey_responses_survey_id", table_name="survey_responses")
    op.drop_table("survey_responses")

    op.drop_index("ix_survey_options_question_id", table_name="survey_options")
    op.drop_table("survey_options")

    op.drop_index("ix_survey_questions_survey_id", table_name="survey_questions")
    op.drop_table("survey_questions")

    op.drop_index("ix_surveys_enabled", table_name="surveys")
    op.drop_table("surveys")
