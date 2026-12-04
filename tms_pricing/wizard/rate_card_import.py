import re
import unicodedata
from datetime import datetime, timedelta
from io import BytesIO

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class TmsRateCardImportWizard(models.TransientModel):
    _name = "tms.rate.card.import.wizard"
    _description = "Importar tarifario desde Excel"

    xlsx_file = fields.Binary(string="Archivo Excel", required=True)
    filename = fields.Char(string="Nombre del archivo")
    replace_existing_rules = fields.Boolean(
        string="Reemplazar reglas y catálogo del tarifario",
        default=True,
        help="Si está activo, se eliminan reglas y productos del tarifario antes de importar.",
    )
    import_as_master_catalog = fields.Boolean(
        string="Importar como catálogo maestro de productos/servicios",
        help=(
            "Marca esta opción para registrar el archivo como datos maestros y "
            "sin asociarlo a un proveedor específico."
        ),
    )

    @api.onchange("filename")
    def _onchange_filename(self):
        if not self.filename:
            self.import_as_master_catalog = False
            return
        normalized = self._normalize_partner_name(self.filename).lower()
        self.import_as_master_catalog = "listado de productos" in normalized

    LEGACY_HEADERS = {"asociado", "rutas", "tarifa"}
    PRODUCT_HEADERS = {"codigo", "nombre", "categoria"}

    @api.model
    def _load_workbook_rows(self, raw_data):
        try:
            from openpyxl import load_workbook
        except ImportError as err:
            load_workbook = None

        if raw_data[:2] == b"PK":  # xlsx
            if not load_workbook:
                raise ValidationError(
                    _("La librería openpyxl no está instalada en el entorno de Odoo.")
                ) from None
            wb = load_workbook(filename=BytesIO(raw_data), data_only=True)
            ws = wb.active
            return [
                [self._normalize_text(cell) for cell in row]
                for row in ws.iter_rows(min_row=1, values_only=True)
            ]

        try:
            import xlrd
            from tempfile import NamedTemporaryFile

            with NamedTemporaryFile(suffix=".xls", delete=True) as tmp:
                tmp.write(raw_data)
                tmp.flush()
                wb = xlrd.open_workbook(tmp.name, formatting_info=False)
                sh = wb.sheet_by_index(0)
                return [
                    [self._normalize_text(sh.cell_value(row_idx, col_idx)) for col_idx in range(sh.ncols)]
                    for row_idx in range(sh.nrows)
                ]
        except Exception as err:
            if load_workbook:
                raise ValidationError(
                    _("No se pudo leer el archivo. Verifique que sea .xls o .xlsx válido.")
                ) from err
            raise ValidationError(
                _("No hay librerías disponibles para leer Excel. Instale openpyxl o xlrd.")
            ) from err

    @staticmethod
    def _normalize_text(value):
        if value is None:
            return ""
        text = str(value).strip()
        if isinstance(value, str):
            text = value
        return text.strip()

    @staticmethod
    def _normalize_partner_name(name):
        return " ".join(name.replace("\u00a0", " ").strip().split())

    @staticmethod
    def _slug(value):
        normalized = unicodedata.normalize("NFD", value).encode("ascii", "ignore").decode().lower()
        slug = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
        return slug or "tarifario"

    @staticmethod
    def _first_number(value):
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        match = re.search(r"-?\d+(?:[.,]\d+)*", str(value))
        if not match:
            return None
        number = match.group()
        if "." in number and "," in number:
            decimal = "." if number.rfind(".") > number.rfind(",") else ","
            thousands = "," if decimal == "." else "."
            number = number.replace(thousands, "").replace(decimal, ".")
        elif re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", number):
            number = number.replace(".", "")
        else:
            number = number.replace(",", ".")
        if number.count(".") > 1:
            return None
        return float(number)

    @staticmethod
    def _header_key(value):
        text = unicodedata.normalize("NFD", str(value)).encode("ascii", "ignore").decode().lower()
        text = re.sub(r"\s+", " ", text).strip()
        text = text.replace("?", "").replace("º", "").replace("#", "").strip()
        return text

    @staticmethod
    def _to_bool(value):
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        return text in {"sí", "si", "s", "yes", "y", "true", "1"}

    @staticmethod
    def _to_date(value):
        if not value:
            return False
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, str):
            text = value.strip()
            for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
                try:
                    return datetime.strptime(text, pattern).date()
                except ValueError:
                    continue
        return False

    @staticmethod
    def _to_int(value):
        if value in (None, "", 0, 0.0):
            return 0
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, (int, float)):
            return int(value)
        text = str(value).strip()
        try:
            return int(float(text))
        except Exception:
            match = re.search(r"(-?\d+)", text)
            if not match:
                return 0
            return int(match.group(1))

    @staticmethod
    def _find_column(headers, expected):
        for idx, header in enumerate(headers):
            key = TmsRateCardImportWizard._header_key(header)
            if expected in key:
                return idx
        return None

    def _load_header_map(self, headers):
        return {
            "codigo": self._find_column(headers, "codigo"),
            "codigo_auxiliar": self._find_column(headers, "codigo auxiliar"),
            "categoria": self._find_column(headers, "categoria"),
            "nombre": self._find_column(headers, "nombre"),
            "codigo_catalogo": self._find_column(headers, "codigo catalogo"),
            "unidad": self._find_column(headers, "unidad"),
            "tipo": self._find_column(headers, "tipo"),
            "tipo_gasto_personal": self._find_column(headers, "tipo gasto personal"),
            "para_la_venta": self._find_column(headers, "para la venta"),
            "cuenta_venta": self._find_column(headers, "cuenta venta"),
            "para_la_compra": self._find_column(headers, "para la compra"),
            "cuenta_compra": self._find_column(headers, "cuenta compra"),
            "inventariable": self._find_column(headers, "inventariable"),
            "cuenta_costo": self._find_column(headers, "cuenta costo"),
            "minimo_inventario": self._find_column(headers, "minimo en inventario"),
            "seriado": self._find_column(headers, "seriado"),
            "pvp_manual": self._find_column(headers, "pvp manual"),
            "pvp1": self._find_column(headers, "pvp1"),
            "pvp1_iva": self._find_column(headers, "pvp1 + iva"),
            "pvp2": self._find_column(headers, "pvp2"),
            "pvp2_iva": self._find_column(headers, "pvp2 + iva"),
            "pvp3": self._find_column(headers, "pvp3"),
            "pvp3_iva": self._find_column(headers, "pvp3 + iva"),
            "pvpdist": self._find_column(headers, "pvpdist"),
            "pvpdist_iva": self._find_column(headers, "pvpdist + iva"),
            "precio_maximo": self._find_column(headers, "precio maximo"),
            "costo": self._find_column(headers, "costo"),
            "porcentaje_iva": self._find_column(headers, "porcentaje iva"),
            "porcentaje_ice": self._find_column(headers, "porcentaje ice"),
            "valor_ice": self._find_column(headers, "valor ice"),
            "tipo_producto": self._find_column(headers, "tipo producto"),
            "para_importacion": self._find_column(headers, "para importacion"),
            "para_orden_compra": self._find_column(headers, "para orden de compra"),
            "maneja_nombre_manual": self._find_column(headers, "maneja nombre manual"),
            "dias_plazo": self._find_column(headers, "dias plazo"),
            "para_pos": self._find_column(headers, "para pos"),
            "codigo_barra": self._find_column(headers, "codigo de barra"),
            "lead_time": self._find_column(headers, "lead time"),
            "ultima_fac_compra": self._find_column(headers, "ultima fac de compra"),
            "fecha_factura": self._find_column(headers, "fecha de factura"),
            "tiene_fotos": self._find_column(headers, "tiene fotos"),
            "ultima_movimiento_ingreso": self._find_column(headers, "ultima mov. de ingreso"),
            "fecha_movimiento": self._find_column(headers, "fecha de movimiento"),
            "asociado": self._find_column(headers, "asociado"),
            "rutas": self._find_column(headers, "rutas"),
            "tarifa": self._find_column(headers, "tarifa"),
            "horas_carga": self._find_column(headers, "horas libres carga inmediata"),
            "horas_ubicacion": self._find_column(headers, "horas libres ubicacion"),
            "alquiler_generador": self._find_column(headers, "alquiler de generador"),
            "alquiler_chasis": self._find_column(headers, "alquiler de chasis"),
            "falso_flete": self._find_column(headers, "falso flete"),
        }

    def _detect_layout(self, rows):
        for row_idx, row in enumerate(rows[:25], start=1):
            headers = [self._normalize_text(cell).lower() for cell in row]
            header_set = set([self._header_key(cell) for cell in headers if cell])
            if self.LEGACY_HEADERS.issubset(header_set):
                return "legacy", row_idx
            if self.PRODUCT_HEADERS.issubset(header_set):
                return "products", row_idx
        return "unknown", 1

    @api.model
    def _parse_route(self, route_name):
        route = self._normalize_text(route_name)
        if not route:
            return None
        if route.upper().startswith("INTERNO "):
            city = route[7:].strip()
            return city, city
        parts = [part.strip() for part in route.split("-")]
        parts = [part for part in parts if part]
        if len(parts) >= 2:
            return parts[0], parts[-1]
        if len(parts) == 1:
            return parts[0], parts[0]
        return None

    @api.model
    def _resolve_partner(self, name):
        partner_name = self._normalize_partner_name(self._normalize_text(name))
        if not partner_name:
            return False
        partner = self.env["res.partner"].search(
            [("name", "=", partner_name), ("is_company", "=", True)], limit=1
        )
        if not partner:
            partner = self.env["res.partner"].search(
                [("name", "ilike", partner_name), ("is_company", "=", True)], limit=1
            )
        if not partner:
            partner = self.env["res.partner"].create(
                {
                    "name": partner_name,
                    "is_company": True,
                }
            )
        return partner

    @api.model
    def _rate_card_code(self, provider_name, company):
        base = self._slug(provider_name).upper()
        return f"TARIFARIO-{base}-{company.id}"

    @api.model
    def _rate_card_name(self, provider_name):
        return _("Tarifario %s") % provider_name

    @api.model
    def _provider_name_from_filename(self):
        filename = self._normalize_text(self.filename or "").replace(".xlsx", "").replace(".xls", "")
        if "-" in filename:
            return self._normalize_partner_name(filename.split("-", 1)[-1].strip())
        if "benhur" in filename.lower() and "cristo" in filename.lower() and "rey" in filename.lower():
            return "BENHURTRANS"
        return "PROVEEDOR"

    @api.model
    def _get_or_create_card(self, provider_name):
        company = self.env.company
        carrier = self._resolve_partner(provider_name)
        if not carrier:
            return None, False
        code = self._rate_card_code(provider_name, company)
        card = self.env["tms.rate.card"].search(
            [("code", "=", code), ("company_id", "=", company.id)], limit=1
        )
        if card:
            card_vals = {
                "name": card.name or self._rate_card_name(provider_name),
                "carrier_id": carrier.id,
                "partner_id": carrier.id,
            }
            if card.partner_id != carrier:
                card_vals["partner_id"] = carrier.id
            if card.carrier_id != carrier:
                card_vals["carrier_id"] = carrier.id
            if card_vals:
                card.write(card_vals)
            return card, False
        card = self.env["tms.rate.card"].create(
            {
                "name": self._rate_card_name(provider_name),
                "code": code,
                "company_id": company.id,
                "partner_id": carrier.id,
                "carrier_id": carrier.id,
                "date_start": fields.Date.context_today(self),
                "date_end": fields.Date.context_today(self)
                            + timedelta(days=365),
                "state": "draft",
            }
        )
        return card, True

    @api.model
    def _get_or_create_master_card(self):
        company = self.env.company
        code = _("CATALOGO-MAESTRO-%s") % company.id
        card = self.env["tms.rate.card"].search(
            [("code", "=", code), ("company_id", "=", company.id)], limit=1
        )
        if card:
            return card, False
        card = self.env["tms.rate.card"].create(
            {
                "name": _("Catálogo maestro de productos y servicios"),
                "code": code,
                "company_id": company.id,
                "date_start": fields.Date.context_today(self),
                "date_end": fields.Date.context_today(self) + timedelta(days=3650),
                "state": "active",
            }
        )
        return card, True

    def _read_legacy_rows(self, header_idx, rows):
        return rows[header_idx:]

    def _import_legacy_row(self, row, row_number, card, created_ids, card_rules_cleared):
        cols = [self._normalize_text(cell) for cell in row[:9]]
        if not any(cols):
            return created_ids, card_rules_cleared, None
        if cols[1].upper() == "ASOCIADO" and cols[2].upper() == "RUTAS":
            return created_ids, card_rules_cleared, None

        associated_raw = cols[1]
        route = cols[2]
        tariff = cols[3]

        if not associated_raw or not route or not tariff:
            return created_ids, card_rules_cleared, _("Fila %s: falta ASOCIADO, RUTAS o TARIFA.") % row_number

        associated = self._normalize_partner_name(associated_raw)
        route_tuple = self._parse_route(route)
        if not route_tuple:
            return created_ids, card_rules_cleared, _("Fila %s: ruta no válida: %s") % (row_number, route)

        origin_name, destination_name = route_tuple
        origin = self._resolve_partner(origin_name)
        destination = self._resolve_partner(destination_name)
        if not origin or not destination:
            return created_ids, card_rules_cleared, _("Fila %s: origen o destino no se pudo resolver.") % row_number

        price = self._first_number(tariff)
        if price is None:
            return created_ids, card_rules_cleared, _("Fila %s: tarifa no válida: %s") % (row_number, tariff)

        if self.replace_existing_rules and card.id not in card_rules_cleared:
            card.rule_ids.unlink()
            card_rules_cleared.add(card.id)

        self.env["tms.rate.rule"].create(
            {
                "rate_card_id": card.id,
                "name": route,
                "operation_type": False,
                "cargo_mode": False,
                "origin_id": origin.id,
                "destination_id": destination.id,
                "base_sale_price": price,
                "base_cost": 0.0,
                "sale_per_km": 0.0,
                "cost_per_km": 0.0,
                "sale_per_kg": 0.0,
                "cost_per_kg": 0.0,
                "minimum_weight": 0.0,
                "maximum_weight": 0.0,
                "minimum_volume": 0.0,
                "maximum_volume": 0.0,
                "minimum_distance": 0.0,
                "maximum_distance": 0.0,
                "route_raw": route,
                "free_hours_load": self._first_number(cols[4]) or 0.0,
                "free_hours_location": self._first_number(cols[5]) or 0.0,
                "generator_rent": self._first_number(cols[6]) or 0.0,
                "chassis_rent": self._first_number(cols[7]) or 0.0,
                "flat_freight": self._first_number(cols[8]) or 0.0,
            }
        )
        created_ids["rules"] += 1
        return created_ids, card_rules_cleared, None

    def _row_value(self, row, index):
        if index is None or index >= len(row):
            return ""
        return self._normalize_text(row[index])

    def _import_product_row(self, row, row_number, card, header_map, created_ids, card_rules_cleared):
        code = self._row_value(row, header_map["codigo"])
        name = self._row_value(row, header_map["nombre"])
        if not code and not name:
            return created_ids, card_rules_cleared, None
        if not code:
            return created_ids, card_rules_cleared, _("Fila %s: código de producto requerido.") % row_number

        if self.replace_existing_rules and card.id not in card_rules_cleared:
            card.catalog_product_ids.unlink()
            card_rules_cleared.add(card.id)

        payload = {
            "rate_card_id": card.id,
            "code": code,
            "code_auxiliary": self._row_value(row, header_map["codigo_auxiliar"]),
            "category": self._row_value(row, header_map["categoria"]),
            "name": name,
            "catalog_code": self._row_value(row, header_map["codigo_catalogo"]),
            "uom_name": self._row_value(row, header_map["unidad"]),
            "product_type": self._row_value(row, header_map["tipo"]),
            "personnel_expense_type": self._row_value(row, header_map["tipo_gasto_personal"]),
            "for_sale": self._to_bool(self._row_value(row, header_map["para_la_venta"])),
            "sale_account": self._row_value(row, header_map["cuenta_venta"]),
            "for_purchase": self._to_bool(self._row_value(row, header_map["para_la_compra"])),
            "purchase_account": self._row_value(row, header_map["cuenta_compra"]),
            "inventory": self._to_bool(self._row_value(row, header_map["inventariable"])),
            "cost_account": self._row_value(row, header_map["cuenta_costo"]),
            "minimum_stock": self._first_number(self._row_value(row, header_map["minimo_inventario"])) or 0.0,
            "serialized": self._to_bool(self._row_value(row, header_map["seriado"])),
            "manual_price": self._to_bool(self._row_value(row, header_map["pvp_manual"])),
            "price_1": self._first_number(self._row_value(row, header_map["pvp1"])) or 0.0,
            "price_1_with_tax": self._first_number(self._row_value(row, header_map["pvp1_iva"])) or 0.0,
            "price_2": self._first_number(self._row_value(row, header_map["pvp2"])) or 0.0,
            "price_2_with_tax": self._first_number(self._row_value(row, header_map["pvp2_iva"])) or 0.0,
            "price_3": self._first_number(self._row_value(row, header_map["pvp3"])) or 0.0,
            "price_3_with_tax": self._first_number(self._row_value(row, header_map["pvp3_iva"])) or 0.0,
            "price_dist": self._first_number(self._row_value(row, header_map["pvpdist"])) or 0.0,
            "price_dist_with_tax": self._first_number(self._row_value(row, header_map["pvpdist_iva"])) or 0.0,
            "max_price": self._first_number(self._row_value(row, header_map["precio_maximo"])) or 0.0,
            "cost_price": self._first_number(self._row_value(row, header_map["costo"])) or 0.0,
            "has_photos": self._to_bool(self._row_value(row, header_map["tiene_fotos"])),
            "vat_percentage": self._first_number(self._row_value(row, header_map["porcentaje_iva"])) or 0.0,
            "ice_percentage": self._first_number(self._row_value(row, header_map["porcentaje_ice"])) or 0.0,
            "ice_value": self._first_number(self._row_value(row, header_map["valor_ice"])) or 0.0,
            "service_type": self._row_value(row, header_map["tipo_producto"]),
            "for_import": self._to_bool(self._row_value(row, header_map["para_importacion"])),
            "for_purchase_order": self._to_bool(self._row_value(row, header_map["para_orden_compra"])),
            "can_use_manual_name": self._to_bool(self._row_value(row, header_map["maneja_nombre_manual"])),
            "credit_days": self._to_int(self._row_value(row, header_map["dias_plazo"])),
            "for_pos": self._to_bool(self._row_value(row, header_map["para_pos"])),
            "barcode": self._row_value(row, header_map["codigo_barra"]),
            "lead_time": self._first_number(self._row_value(row, header_map["lead_time"])) or 0.0,
            "last_incoming_movement": self._row_value(row, header_map["ultima_movimiento_ingreso"]),
            "incoming_movement_date": self._to_date(self._row_value(row, header_map["fecha_movimiento"])) or False,
            "last_purchase_invoice": self._row_value(row, header_map["ultima_fac_compra"]),
            "last_purchase_invoice_date": self._to_date(self._row_value(row, header_map["fecha_factura"])) or False,
        }
        existing = self.env["tms.rate.card.product"].search([
            ("rate_card_id", "=", card.id),
            ("code", "=", payload["code"]),
            ("name", "=", payload["name"]),
        ], limit=1)
        if existing:
            existing.write(payload)
            existing.action_sync_product()
        else:
            self.env["tms.rate.card.product"].create(payload).action_sync_product()
        created_ids["products"] += 1
        return created_ids, card_rules_cleared, None

    def action_import(self):
        self.ensure_one()
        if not self.xlsx_file:
            raise ValidationError(_("Adjunte un archivo Excel válido."))

        raw = bytes(self.xlsx_file)
        rows = self._load_workbook_rows(raw)
        if not rows:
            raise ValidationError(_("El archivo no contiene filas de datos."))

        layout, header_idx = self._detect_layout(rows)
        if layout == "unknown":
            raise ValidationError(
                _("No se pudo detectar el formato del archivo. "
                  "Use el formato histórico (ASOCIADO/RUTAS/TARIFA) o el de catálogo FZT.")
            )

        headers = rows[header_idx - 1]
        header_map = self._load_header_map(headers)
        data_rows = self._read_legacy_rows(header_idx, rows)

        if layout == "products" and self.import_as_master_catalog:
            card, _is_new_card = self._get_or_create_master_card()
        else:
            provider_name = self._provider_name_from_filename()
            card, _is_new_card = self._get_or_create_card(provider_name)
        if not card:
            raise ValidationError(_("No se pudo crear u obtener el tarifario de importación."))

        created_cards = self.env["tms.rate.card"]
        created_cards |= card
        created_ids = {"rules": 0, "products": 0}
        errors = []
        card_rules_cleared = set()

        if layout == "legacy":
            associated_index = header_map["asociado"]
            if associated_index is None:
                associated_index = 1
            for row_idx, row in enumerate(data_rows, start=header_idx + 1):
                if not row:
                    continue
                if len(row) <= associated_index:
                    continue
                associated_raw = self._normalize_text(row[associated_index])
                if not associated_raw:
                    continue
                effective_card, _is_new_card = self._get_or_create_card(associated_raw)
                if not effective_card:
                    errors.append(_("Fila %s: no se pudo obtener/crear el tarifario: %s") % (row_idx, associated_raw))
                    continue
                card = effective_card
                if card not in created_cards:
                    created_cards |= card
                created_ids, card_rules_cleared, error = self._import_legacy_row(
                    row=row,
                    row_number=row_idx,
                    card=card,
                    created_ids=created_ids,
                    card_rules_cleared=card_rules_cleared,
                )
                if error:
                    errors.append(error)
        else:
            for row_idx, row in enumerate(data_rows, start=header_idx + 1):
                created_ids, card_rules_cleared, error = self._import_product_row(
                    row=row,
                    row_number=row_idx,
                    card=card,
                    header_map=header_map,
                    created_ids=created_ids,
                    card_rules_cleared=card_rules_cleared,
                )
                if error:
                    errors.append(error)

        message = _(
            "Importación terminada. Tarifa: %s, reglas creadas/actualizadas: %s, productos/servicios: %s."
            % (len(created_cards), created_ids["rules"], created_ids["products"])
        )
        if errors:
            message += _("\nErrores: %s") % len(errors)
            message += "\n" + "\n".join(errors[:30])

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Importación completada"),
                "message": message,
                "type": "success" if not errors else "warning",
                "sticky": True,
            },
        }
