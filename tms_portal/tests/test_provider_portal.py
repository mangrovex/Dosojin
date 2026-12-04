from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase


class TestProviderPortalSecurity(TransactionCase):
    def _create_partner(self, name, **kwargs):
        values = {
            "name": name,
            "is_company": True,
            "email": f"{name.lower().replace(' ', '_')}@example.com",
        }
        values.update(kwargs)
        return self.env["res.partner"].create(values)

    def _create_order(self, partner, provider_partner, service_type, cargo_mode, origin, destination, **vals):
        values = {
            "partner_id": partner.id,
            "service_type_id": service_type.id,
            "cargo_mode_id": cargo_mode.id,
            "origin_partner_id": origin.id,
            "destination_partner_id": destination.id,
            "provider_id": provider_partner.id,
            "state": vals.get("state", "completed"),
        }
        if vals.get("planned_datetime"):
            values["planned_datetime"] = vals["planned_datetime"]
        if vals.get("deadline_datetime"):
            values["deadline_datetime"] = vals["deadline_datetime"]
        values["line_ids"] = [
            Command.create(
                {
                    "name": "Carga test",
                    "service_type_id": service_type.id,
                    "cargo_mode_id": cargo_mode.id,
                    "revenue_amount": 250.0,
                    "cost_amount": 150.0,
                }
            )
        ]
        return self.env["tms.transport.order"].create(values)

    def _create_provider_user(self, name, partner):
        base_portal = self.env.ref("base.group_portal")
        partner_group = self.env.ref("tms_manex_core.group_tms_provider")
        return self.env["res.users"].create(
            {
                "name": f"Usuario {name}",
                "login": f"user_{name.lower().replace(' ', '_')}",
                "email": f"{name.lower().replace(' ', '_')}@example.com",
                "partner_id": partner.id,
                "group_ids": [
                    Command.set([base_portal.id, partner_group.id]),
                ],
            }
        )

    def test_provider_can_only_operate_own_provider_orders(self):
        service_type = self.env.ref("tms_manex_core.service_type_transport")
        cargo_mode = self.env.ref("tms_manex_core.cargo_mode_general")
        customer = self._create_partner("Cliente test", customer_rank=1)
        origin = self._create_partner("Origen")
        destination = self._create_partner("Destino")

        provider_a = self._create_partner("Proveedor Alfa")
        provider_b = self._create_partner("Proveedor Beta")

        order = self._create_order(
            partner=customer,
            provider_partner=provider_a,
            service_type=service_type,
            cargo_mode=cargo_mode,
            origin=origin,
            destination=destination,
            state="provider_assigned",
            planned_datetime=fields.Datetime.now(),
            deadline_datetime=fields.Datetime.now() + timedelta(hours=6),
        )

        provider_order = self.env["tms.provider.order"].create(
            {
                "order_id": order.id,
                "provider_id": provider_a.id,
                "proposed_rate": 120.0,
                "state": "sent",
            }
        )

        user_a = self._create_provider_user("proveedor-alfa", provider_a)
        user_b = self._create_provider_user("proveedor-beta", provider_b)

        provider_order.with_user(user_a).action_accept()
        self.assertEqual(provider_order.state, "accepted")
        self.assertEqual(order.tms_state, "provider_accepted")

        provider_order_b = self.env["tms.provider.order"].create(
            {
                "order_id": order.id,
                "provider_id": provider_a.id,
                "proposed_rate": 125.0,
                "state": "sent",
            }
        )
        with self.assertRaises((UserError, AccessError)):
            provider_order_b.with_user(user_b).action_reject()

    def test_portal_record_rule_limits_provider_order_visibility(self):
        service_type = self.env.ref("tms_manex_core.service_type_transport")
        cargo_mode = self.env.ref("tms_manex_core.cargo_mode_general")
        customer = self._create_partner("Cliente visibilidad", customer_rank=1)
        origin = self._create_partner("Origen vis")
        destination = self._create_partner("Destino vis")

        provider_a = self._create_partner("Proveedor Uno")
        provider_b = self._create_partner("Proveedor Dos")
        order = self._create_order(
            partner=customer,
            provider_partner=provider_a,
            service_type=service_type,
            cargo_mode=cargo_mode,
            origin=origin,
            destination=destination,
            state="provider_assigned",
            planned_datetime=fields.Datetime.now(),
            deadline_datetime=fields.Datetime.now() + timedelta(hours=6),
        )
        provider_order = self.env["tms.provider.order"].create(
            {
                "order_id": order.id,
                "provider_id": provider_a.id,
                "proposed_rate": 130.0,
                "state": "sent",
            }
        )

        user_b = self._create_provider_user("proveedor-dos", provider_b)
        hidden = self.env["tms.provider.order"].with_user(user_b).search([("id", "=", provider_order.id)])
        self.assertEqual(len(hidden), 0)
