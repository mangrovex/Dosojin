# -*- coding: utf-8 -*-
import base64
import binascii
import hashlib
import re
from urllib.parse import urlsplit

from odoo import http
from odoo.addons.web.controllers.home import Home as WebHome
from odoo.http import request
from odoo.tools.mimetypes import guess_mimetype

_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?")
_ORIENTATIONS = {"left", "middle", "right"}


class Home(WebHome):
    """Add presentation values while retaining Odoo's native login flow."""

    @http.route()
    def web_login(self, redirect=None, **kw):
        response = super().web_login(redirect=redirect, **kw)
        if not response.is_qweb or response.template != "web.login":
            return response

        response.qcontext.update({
            "login_style_enabled": False,
            "login_orientation": "middle",
            "login_background_style": None,
            "login_has_custom_background": False,
        })
        params = request.env["ir.config_parameter"].sudo()
        orientation = params.get_str("web_login_styles.orientation")
        if orientation not in _ORIENTATIONS:
            return response

        background_style = "min-height: 100vh; background-size: cover; background-position: center;"
        has_custom_background = False
        background = params.get_str("web_login_styles.background")
        if background == "color":
            color = params.get_str("web_login_styles.color", "")
            if _COLOR_RE.fullmatch(color):
                background_style += f" background-color: {color};"
                has_custom_background = True
        elif background == "image" and (image := params.get_str("web_login_styles.image")):
            image_version = hashlib.sha256(image.encode()).hexdigest()[:16]
            background_style += (
                " background-image: url('/mgv_web_login/background"
                f"?v={image_version}');"
            )
            has_custom_background = True
        elif background == "url":
            url = params.get_str("web_login_styles.url", "")
            if urlsplit(url).scheme.lower() in {"http", "https"}:
                safe_url = url.replace("\\", "\\\\").replace("'", "\\'")
                background_style += f" background-image: url('{safe_url}');"
                has_custom_background = True

        response.qcontext.update({
            "login_style_enabled": True,
            "login_orientation": orientation,
            "login_background_style": background_style,
            "login_has_custom_background": has_custom_background,
        })
        return response

    @http.route(
        "/mgv_web_login/background",
        type="http",
        auth="public",
        methods=["GET"],
        readonly=True,
    )
    def web_login_background(self, v=None):
        image = request.env["ir.config_parameter"].sudo().get_str(
            "web_login_styles.image"
        )
        if not image:
            return request.not_found()
        try:
            content = base64.b64decode(image, validate=True)
        except (binascii.Error, ValueError, TypeError):
            return request.not_found()
        mimetype = guess_mimetype(content)
        if not mimetype.startswith("image/"):
            return request.not_found()

        return request.make_response(
            content,
            headers=[
                ("Content-Type", mimetype),
                ("Cache-Control", "no-store, max-age=0"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
