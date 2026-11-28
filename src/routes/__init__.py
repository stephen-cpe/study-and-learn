"""
Routes package — split domain modules attached to a single Blueprint.

The ``bp`` blueprint (registered as ``'main'``) is defined here and
imported by each sub-module to register their routes.  ``url_for``
references remain ``url_for('main.XXX')`` throughout the application.
"""
from flask import Blueprint

bp = Blueprint('main', __name__)

MAX_FILES = 5
PASS_THRESHOLD = 80

# ── Import sub-modules so routes are registered ─────────────────────────
# ── Error Handlers (app-level) ──────────────────────────────────────────
from src import db
from src.routes import (
    admin,  # noqa: E402, F401
    auth,  # noqa: E402, F401
    dashboard,  # noqa: E402, F401
    lessons,  # noqa: E402, F401
    processing,  # noqa: E402, F401
)


@bp.app_errorhandler(400)
def bad_request(e):
    from flask import g, render_template

    from src.routes._helpers import cue_mascot
    # Error pages are scripted-only: the http_* pools cover every mascot
    # and the server itself may be failing (docs/MASCOTS.md section 2).
    g.mascot_scripted_only = True
    cue_mascot('http_400')
    return render_template('error.html', code=400,
                           message='Bad Request',
                           detail='The server could not understand the request.'), 400


@bp.app_errorhandler(403)
def forbidden(e):
    from flask import g, render_template

    from src.routes._helpers import cue_mascot
    g.mascot_scripted_only = True
    cue_mascot('http_403')
    return render_template('error.html', code=403,
                           message='Access Denied',
                           detail='You do not have permission to access this page.'), 403


@bp.app_errorhandler(404)
def not_found(e):
    from flask import g, render_template

    from src.routes._helpers import cue_mascot
    g.mascot_scripted_only = True
    cue_mascot('http_404')
    return render_template('error.html', code=404,
                           message='Page Not Found',
                           detail='The page you are looking for does not exist.'), 404


@bp.app_errorhandler(500)
def internal_error(e):
    from flask import g, render_template

    from src.routes._helpers import cue_mascot
    db.session.rollback()
    g.mascot_scripted_only = True
    cue_mascot('http_500')
    return render_template('error.html', code=500,
                           message='Internal Server Error',
                           detail='Something went wrong on our end. Please try again later.'), 500
