from odoo.tests.common import TransactionCase
from odoo.tools.binary import BinaryBytes


class TestTmsRateCardImport(TransactionCase):
    def _build_excel(self):
        from io import BytesIO

        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(
            [None, "ASOCIADO", "RUTAS", "TARIFA", "HORAS LIBRES CARGA INMEDIATA", "HORAS LIBRES UBICACIÓN / RETIRO",
             "ALQUILER DE GENERADOR", "ALQUILER DE CHASIS", "FALSO FLETE"])
        ws.append([])
        ws.append([None, "BENHURTRANS", "GYE - DURAN", "$300", "8 HORAS", "4 HORAS", "130 +IVA", "30 + IVA", 0.75])
        ws.append([None, "BENHURTRANS", "POSORJA - GYE", "$450", "8 HORAS", "4 HORAS", "130 +IVA", "30 + IVA", 0.75])

        stream = BytesIO()
        wb.save(stream)
        return BinaryBytes(stream.getvalue())

    def test_import_pricing_from_excel(self):
        payload = self._build_excel()
        wizard = self.env["tms.rate.card.import.wizard"].create(
            {"xlsx_file": payload, "filename": "tarifario.xlsx"}
        )
        action = wizard.action_import()
        self.assertTrue(action["type"] in ("ir.actions.client", "ir.actions.act_window_close"))
        carrier = self.env["res.partner"].search([("name", "=", "BENHURTRANS")], limit=1)
        self.assertTrue(carrier)
        expected_code = f"TARIFARIO-{carrier.name.upper()}-{self.env.company.id}"
        card = self.env["tms.rate.card"].search(
            [("code", "=", expected_code)], limit=1
        )
        self.assertTrue(card, "No se creó el tarifario esperado")
        self.assertEqual(len(card.rule_ids), 2)
        for rule in card.rule_ids:
            self.assertEqual(rule.base_cost, 0)
            self.assertTrue(rule.origin_id and rule.destination_id)
            self.assertGreater(rule.base_sale_price, 0)
        rule = card.rule_ids.filtered(
            lambda r: r.origin_id.name == "GYE" and r.destination_id.name == "DURAN"
        )
        self.assertTrue(rule)
        self.assertEqual(rule.base_sale_price, 300.0)

    def _build_products_xls(self):
        import xlwt
        from io import BytesIO

        wb = xlwt.Workbook()
        ws = wb.add_sheet("Productos1")
        headers = [
            "Código",
            "Código Auxiliar",
            "Categoría",
            "Nombre",
            "Código Catálogo",
            "Unidad",
            "Tipo",
            "Tipo gasto personal",
            "Para la venta",
            "Cuenta Venta",
            "Para la compra",
            "Cuenta Compra",
            "Inventariable",
            "Cuenta Costo",
            "Mínimo en Inventario",
            "Seriado",
            "PVP Manual",
            "PVP1",
            "PVP1 + IVA",
            "PVP2",
            "PVP2 + IVA",
            "PVP3",
            "PVP3 + IVA",
            "PVPDist",
            "PVPDist + IVA",
            "Precio Máximo",
            "Costo",
            "Stock",
            "Tiene fotos",
            "Porcentaje IVA",
            "Porcentaje ICE",
            "Valor ICE",
            "Tipo Producto",
            "Para Importacion",
            "Para Orden de Compra",
            "Maneja Nombre Manual",
            "Dias Plazo",
            "Para POS",
            "Codigo de Barra",
            "Lead Time",
            "Últ. Mov. de Ingreso",
            "Fecha de Movimiento",
            "Últ. Fac. de Compra",
            "Fecha de Factura",
        ]
        for idx, value in enumerate(headers):
            ws.write(3, idx, value)
        ws.write(4, 0, "S001")
        ws.write(4, 2, "SERVICIOS")
        ws.write(4, 3, "SERVICIOS COMPLEMENTARIOS EN EXPORTACION")
        ws.write(4, 6, "Servicio")
        ws.write(4, 8, "Sí")
        ws.write(4, 10, "")
        ws.write(4, 16, "Sí")
        ws.write(4, 17, 120.5)
        ws.write(4, 18, 138.58)

        stream = BytesIO()
        wb.save(stream)
        return BinaryBytes(stream.getvalue())

    def test_import_product_catalog_from_fzt_format(self):
        payload = self._build_products_xls()
        wizard = self.env["tms.rate.card.import.wizard"].create(
            {"xlsx_file": payload, "filename": "TARIFARIO PROVEEDOR CRISTO REY - BENHURTRANS.xls"}
        )
        action = wizard.action_import()
        self.assertTrue(action["type"] in ("ir.actions.client", "ir.actions.act_window_close"))
        carrier = self.env["res.partner"].search([("name", "=", "BENHURTRANS")], limit=1)
        self.assertTrue(carrier)
        expected_code = f"TARIFARIO-{carrier.name.upper()}-{self.env.company.id}"
        card = self.env["tms.rate.card"].search([("code", "=", expected_code)], limit=1)
        self.assertTrue(card)
        self.assertEqual(len(card.catalog_product_ids), 1)
        product_line = card.catalog_product_ids
        self.assertEqual(product_line.code, "S001")
        self.assertEqual(product_line.name, "SERVICIOS COMPLEMENTARIOS EN EXPORTACION")
        self.assertEqual(product_line.price_1, 120.5)
        self.assertTrue(product_line.product_id)

    def test_import_product_catalog_as_master_data(self):
        payload = self._build_products_xls()
        wizard = self.env["tms.rate.card.import.wizard"].create(
            {
                "xlsx_file": payload,
                "filename": "LISTADO DE PRODUCTOS FZT.xls",
                "import_as_master_catalog": True,
            }
        )
        wizard.action_import()
        master_code = "CATALOGO-MAESTRO-%s" % self.env.company.id
        card = self.env["tms.rate.card"].search([("code", "=", master_code)], limit=1)
        self.assertTrue(card)
        self.assertEqual(len(card.catalog_product_ids), 1)
        self.assertEqual(card.catalog_product_ids.code, "S001")
        self.assertTrue(card.catalog_product_ids.product_tmpl_id)
