import click

from app.constants import ROLE_ADMIN, ROLE_EMPLOYER
from app.extensions import db
from app.models import User


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        """Create an administrator account (there is no public admin registration)."""
        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            raise click.ClickException("That email is already registered.")
        admin = User(name=name.strip(), email=email, role=ROLE_ADMIN, is_verified=True)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Administrator created: {email}")

    @app.cli.command("verify-employer")
    @click.option("--email", prompt=True)
    def verify_employer(email):
        """Verify an employer so they can post jobs (until the admin screen exists in phase 11)."""
        user = User.query.filter_by(
            email=email.strip().lower(), role=ROLE_EMPLOYER
        ).first()
        if user is None:
            raise click.ClickException("No employer with that email.")
        user.is_verified = True
        db.session.commit()
        click.echo(f"Employer verified: {user.email}")
