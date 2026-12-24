"""Imports every module's models, so Base.metadata holds all 29 tables (used by the tests)."""

from app.core.models import Base
from app.events import models as events_models
from app.modules.admin import models as admin_models
from app.modules.auth import models as auth_models
from app.modules.budgets import models as budgets_models
from app.modules.coach import models as coach_models
from app.modules.evals import models as evals_models
from app.modules.exports import models as exports_models
from app.modules.fx import models as fx_models
from app.modules.guardrails import models as guardrails_models
from app.modules.imports import models as imports_models
from app.modules.notifications import models as notifications_models
from app.modules.rag import models as rag_models
from app.modules.templates import models as templates_models
from app.modules.transactions import models as transactions_models
from app.modules.usage import models as usage_models
from app.modules.users import models as users_models

__all__ = [
    "Base",
    "admin_models",
    "auth_models",
    "budgets_models",
    "coach_models",
    "evals_models",
    "events_models",
    "exports_models",
    "fx_models",
    "guardrails_models",
    "imports_models",
    "notifications_models",
    "rag_models",
    "templates_models",
    "transactions_models",
    "usage_models",
    "users_models",
]
