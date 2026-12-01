"""Unit tests for SwaraSadhana authentication UI, signup form, and emblem rendering."""

import base64
import inspect
from pathlib import Path
import xml.etree.ElementTree as ET

import auth_ui
from auth_ui import EMBLEM_SVG_PATH, get_emblem_base64, render_signup_form
from database import create_user, init_db, authenticate_user


def test_emblem_svg_file_exists_and_is_valid_xml():
    """Verify assets/swarasadhana_emblem.svg exists and parses as valid XML."""
    assert EMBLEM_SVG_PATH.is_file(), f"Emblem SVG file missing at {EMBLEM_SVG_PATH}"
    
    content = EMBLEM_SVG_PATH.read_text(encoding="utf-8")
    assert "<svg" in content
    assert "</svg>" in content

    # Must parse without XML syntax errors
    root = ET.fromstring(content)
    assert root.tag.endswith("svg")
    assert root.attrib.get("viewBox") == "0 0 100 100"


def test_get_emblem_base64_encodes_cleanly():
    """Verify SVG is converted into valid Base64 data URI string."""
    b64_str = get_emblem_base64()
    assert isinstance(b64_str, str)
    assert len(b64_str) > 100

    # Ensure decoded bytes match the original SVG
    decoded = base64.b64decode(b64_str).decode("utf-8")
    assert "<svg" in decoded
    assert "</svg>" in decoded


def test_signup_form_does_not_contain_preferred_shruti():
    """Verify Preferred Shruti input and label are completely removed from the signup form source."""
    source_code = inspect.getsource(render_signup_form)

    # Must NOT have Preferred Shruti selectbox or label
    assert "Preferred Shruti" not in source_code
    assert "signup_shruti" not in source_code
    assert "CARNATIC_KATTAI_MAP" not in inspect.getsource(auth_ui)

    # Must still contain standard user registration fields
    assert "signup_name" in source_code
    assert "signup_email" in source_code
    assert "signup_password" in source_code
    assert "Create My Account" in source_code


def test_create_user_without_explicit_shruti(tmp_path: Path):
    """Verify creating a user without preferred_shruti succeeds and assigns the default shruti."""
    db_file = tmp_path / "test_auth_registration.db"
    init_db(db_file)

    ok, msg, user = create_user(
        email="new_sadhaka@carnatic.org",
        password="ValidPassword123",
        full_name="New Sadhaka",
        db_path=db_file,
    )

    assert ok is True
    assert user is not None
    assert user["email"] == "new_sadhaka@carnatic.org"
    assert user["full_name"] == "New Sadhaka"
    assert user["preferred_shruti"] == "1 Kattai (C)"

    # Verify user can authenticate cleanly
    auth_ok, auth_msg, auth_user = authenticate_user("new_sadhaka@carnatic.org", "ValidPassword123", db_path=db_file)
    assert auth_ok is True
    assert auth_user["id"] == user["id"]
