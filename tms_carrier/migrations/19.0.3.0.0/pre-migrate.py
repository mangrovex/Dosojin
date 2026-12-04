from psycopg2 import sql


def migrate(cr, version):
    """Permite conservar intentos rechazados al reasignar un mismo servicio."""
    cr.execute(
        """
        SELECT constraint_record.conname
          FROM pg_constraint AS constraint_record
         WHERE constraint_record.conrelid = 'tms_carrier_service_order'::regclass
           AND constraint_record.contype = 'u'
           AND pg_get_constraintdef(constraint_record.oid)
               = 'UNIQUE (service_order_id)'
        """
    )
    for (constraint_name,) in cr.fetchall():
        cr.execute(
            sql.SQL(
                "ALTER TABLE tms_carrier_service_order DROP CONSTRAINT {}"
            ).format(sql.Identifier(constraint_name))
        )
