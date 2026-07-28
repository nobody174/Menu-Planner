from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    ForeignKey,
    JSON,
    Text,
    Boolean,
    Date,
    Table,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
import uuid
from database.database import Base


def utcnow():
    return datetime.now(timezone.utc)


# Use String for SQLite compatibility, UUID for PostgreSQL
def create_id_column():
    """Create ID column compatible with both SQLite and PostgreSQL."""
    return Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))


# Association table for many-to-many relationship between WeeklyMenu and Recipe
menu_recipes = Table(
    "menu_recipes",
    Base.metadata,
    Column("menu_id", String(36), ForeignKey("weekly_menus.id"), primary_key=True),
    Column("recipe_id", String(36), ForeignKey("recipes.id"), primary_key=True),
    Column("day", String(20), primary_key=True),  # Monday, Tuesday, etc.
)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Referral tracking (attribution only - no reward logic yet)
    referral_code = Column(String(12), unique=True, nullable=False, index=True)
    referred_by_user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    referred_by_code = Column(
        String(12), nullable=True
    )  # raw code, survives referrer deletion

    # Optional shared-device PIN: lets the account holder re-select "Owner" from
    # the profile picker with a short PIN instead of the full account password.
    # NULL means no PIN set yet - falls back to requiring the full password.
    pin_hash = Column(String(255), nullable=True)

    # Email confirmation: login is blocked until this is set (see
    # core/auth_helpers.py create_user/confirm_email). NULL = not yet
    # confirmed. email_confirmation_token is cleared once used, so a stale
    # token can't be replayed after confirmation already happened.
    email_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    email_confirmation_token = Column(String(64), nullable=True, index=True)

    # Password reset: token is set when user requests a reset, cleared once used.
    password_reset_token = Column(String(64), nullable=True, index=True)
    password_reset_requested_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    households = relationship("Household", back_populates="owner")
    household_members = relationship("HouseholdMember", back_populates="user")

    def __repr__(self):
        return f"<User {self.email}>"


class Household(Base):
    __tablename__ = "households"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    owner_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Unused (servings-based shopping list scaling was removed 2026-06-30 -
    # households just edit a recipe's own ingredient list if they need to
    # adjust quantities). Column kept rather than dropped to avoid an extra
    # migration; safe to ignore.
    default_servings = Column(Integer, default=4, nullable=False)

    # JSONB columns for household data storage (replaces file-based storage)
    recipes_db = Column(JSON, nullable=True)
    pantry = Column(JSON, nullable=True)
    weekly_menu = Column(JSON, nullable=True)
    categories = Column(JSON, nullable=True)
    activity_log = Column(JSON, nullable=True)
    removed_categories = Column(JSON, nullable=True)
    imported_packs = Column(JSON, nullable=True)

    # Relationships
    owner = relationship("User", back_populates="households")
    members = relationship(
        "HouseholdMember", back_populates="household", cascade="all, delete-orphan"
    )
    recipes = relationship(
        "Recipe", back_populates="household", cascade="all, delete-orphan"
    )
    menus = relationship(
        "WeeklyMenu", back_populates="household", cascade="all, delete-orphan"
    )
    shopping_lists = relationship(
        "ShoppingList", back_populates="household", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Household {self.name}>"


class HouseholdMember(Base):
    __tablename__ = "household_members"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    household_id = Column(
        String(36), ForeignKey("households.id"), nullable=False, index=True
    )
    user_id = Column(
        String(36), ForeignKey("users.id"), nullable=True, index=True
    )  # NULL for profiles (no own login)
    role = Column(String(50), default="viewer", nullable=False)  # owner, editor, viewer
    joined_at = Column(DateTime(timezone=True), default=utcnow)

    # Profile fields (used when user_id is NULL - a "Netflix-style" profile under an account holder)
    is_profile = Column(Boolean, default=False, nullable=False)
    display_name = Column(
        String(100), nullable=True
    )  # shown for profiles instead of User.email
    avatar_type = Column(String(20), nullable=True)  # 'preset', 'upload', or NULL
    avatar_value = Column(
        String(500), nullable=True
    )  # preset filename or uploaded image path/URL

    # Relationships
    household = relationship("Household", back_populates="members")
    user = relationship("User", back_populates="household_members")

    def __repr__(self):
        label = self.display_name if self.is_profile else self.user_id
        return f"<HouseholdMember {label} in {self.household_id}>"


class Recipe(Base):
    __tablename__ = "recipes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    household_id = Column(
        String(36), ForeignKey("households.id"), nullable=True, index=True
    )  # NULL = public recipes
    title = Column(String(255), nullable=False)
    subtitle = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    difficulty = Column(String(50), default="Easy", nullable=False)
    time_minutes = Column(Integer, default=30, nullable=False)
    category = Column(String(100), nullable=True)
    instructions = Column(JSON, nullable=True)  # Array of instruction strings
    comment = Column(Text, nullable=True)
    allergens = Column(JSON, nullable=True)  # Array of allergen strings
    created_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Relationships
    household = relationship("Household", back_populates="recipes")
    ingredients = relationship(
        "RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Recipe {self.title}>"

    def to_dict(self):
        """Convert to dict for JSON serialization."""
        return {
            "id": str(self.id),
            "title": self.title,
            "subtitle": self.subtitle,
            "description": self.description,
            "difficulty": self.difficulty,
            "time_minutes": self.time_minutes,
            "category": self.category,
            "instructions": self.instructions or [],
            "comment": self.comment or "",
            "allergens": self.allergens or [],
            "ingredients": [ing.to_dict() for ing in self.ingredients],
        }


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    recipe_id = Column(String(36), ForeignKey("recipes.id"), nullable=False)
    name = Column(String(255), nullable=False)
    quantity = Column(Float, default=0, nullable=False)
    unit = Column(String(50), nullable=True)
    allergens = Column(JSON, nullable=True)  # Array of allergen strings

    # Relationships
    recipe = relationship("Recipe", back_populates="ingredients")

    def __repr__(self):
        return f"<RecipeIngredient {self.name}>"

    def to_dict(self):
        return {
            "name": self.name,
            "quantity": self.quantity,
            "unit": self.unit,
            "allergens": self.allergens or [],
        }


class WeeklyMenu(Base):
    __tablename__ = "weekly_menus"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    household_id = Column(
        String(36), ForeignKey("households.id"), nullable=False, index=True
    )
    week_start = Column(Date, nullable=False)
    week_end = Column(Date, nullable=False)
    dinners = Column(JSON, nullable=True)  # Array of {day, recipe_id}
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Relationships
    household = relationship("Household", back_populates="menus")

    def __repr__(self):
        return f"<WeeklyMenu {self.week_start}>"

    def to_dict(self):
        return {
            "id": str(self.id),
            "week_start": self.week_start.isoformat(),
            "week_end": self.week_end.isoformat(),
            "dinners": self.dinners or [],
        }


class Survey(Base):
    __tablename__ = "surveys"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    enabled = Column(Boolean, default=False, nullable=False, index=True)
    created_by_user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Relationships
    questions = relationship(
        "SurveyQuestion",
        back_populates="survey",
        cascade="all, delete-orphan",
        order_by="SurveyQuestion.display_order",
    )
    responses = relationship(
        "SurveyResponse", back_populates="survey", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Survey {self.name}>"


class SurveyQuestion(Base):
    __tablename__ = "survey_questions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    survey_id = Column(String(36), ForeignKey("surveys.id"), nullable=False, index=True)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(50), nullable=False)  # "radio" | "text"
    required = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)

    # Relationships
    survey = relationship("Survey", back_populates="questions")
    options = relationship(
        "SurveyOption",
        back_populates="question",
        cascade="all, delete-orphan",
        order_by="SurveyOption.display_order",
    )
    responses = relationship(
        "SurveyResponse", back_populates="question", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<SurveyQuestion {self.question_text[:40]}>"


class SurveyOption(Base):
    __tablename__ = "survey_options"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    question_id = Column(
        String(36), ForeignKey("survey_questions.id"), nullable=False, index=True
    )
    label = Column(String(255), nullable=False)
    display_order = Column(Integer, default=0, nullable=False)

    # Relationships
    question = relationship("SurveyQuestion", back_populates="options")

    def __repr__(self):
        return f"<SurveyOption {self.label}>"


class SurveyResponse(Base):
    __tablename__ = "survey_responses"
    __table_args__ = (
        UniqueConstraint(
            "survey_id",
            "household_id",
            "question_id",
            name="uq_survey_response_household_question",
        ),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    survey_id = Column(String(36), ForeignKey("surveys.id"), nullable=False, index=True)
    household_id = Column(
        String(36), ForeignKey("households.id"), nullable=False, index=True
    )
    question_id = Column(
        String(36), ForeignKey("survey_questions.id"), nullable=False, index=True
    )
    answer_value = Column(String(255), nullable=True)  # selected option label/value
    answer_text = Column(Text, nullable=True)  # free-text answer/comment
    responded_at = Column(DateTime(timezone=True), default=utcnow)

    # Relationships
    survey = relationship("Survey", back_populates="responses")
    question = relationship("SurveyQuestion", back_populates="responses")
    household = relationship("Household")

    def __repr__(self):
        return f"<SurveyResponse {self.household_id} -> {self.question_id}>"


class ShoppingList(Base):
    __tablename__ = "shopping_lists"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    household_id = Column(
        String(36), ForeignKey("households.id"), nullable=False, index=True
    )
    menu_id = Column(String(36), ForeignKey("weekly_menus.id"), nullable=True)
    data = Column(JSON, nullable=True)  # Full shopping list structure
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Relationships
    household = relationship("Household", back_populates="shopping_lists")

    def __repr__(self):
        return f"<ShoppingList {self.household_id}>"
