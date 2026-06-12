from app.extension import db
from app.models import ActivityLog


def log_activity(operator_id, action, description, target_id=None, target_type=None):
    log = ActivityLog(
        operator_id=operator_id,
        action=action,
        description=description,
        target_id=target_id,
        target_type=target_type
    )
    db.session.add(log)
