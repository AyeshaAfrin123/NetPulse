from django.core.management.base import BaseCommand
from django.db import transaction

from devices.models import Device


DEVICES = (
    ('H8-RTR-101', 'Chennai Edge Router', 'Router', '10.80.1.1', 'Online', 'Chennai'),
    ('H8-RTR-102', 'Bengaluru Core Router', 'Router', '10.80.2.1', 'Online', 'Bengaluru'),
    ('H8-RTR-103', 'Hyderabad Branch Router', 'Router', '10.80.3.1', 'Offline', 'Hyderabad'),
    ('H8-RTR-104', 'Coimbatore Edge Router', 'Router', '10.80.4.1', 'Online', 'Coimbatore'),
    ('H8-RTR-105', 'Mumbai Core Router', 'Router', '10.80.5.1', 'Online', 'Mumbai'),
    ('H8-SWT-101', 'Chennai Access Switch', 'Switch', '10.80.1.2', 'Online', 'Chennai'),
    ('H8-SWT-102', 'Bengaluru Floor Switch', 'Switch', '10.80.2.2', 'Offline', 'Bengaluru'),
    ('H8-SWT-103', 'Hyderabad Access Switch', 'Switch', '10.80.3.2', 'Online', 'Hyderabad'),
    ('H8-SWT-104', 'Coimbatore Floor Switch', 'Switch', '10.80.4.2', 'Offline', 'Coimbatore'),
    ('H8-SWT-105', 'Mumbai Access Switch', 'Switch', '10.80.5.2', 'Online', 'Mumbai'),
    ('H8-SRV-101', 'Chennai Application Server', 'Server', '10.80.1.3', 'Online', 'Chennai'),
    ('H8-SRV-102', 'Bengaluru Database Server', 'Server', '10.80.2.3', 'Online', 'Bengaluru'),
    ('H8-SRV-103', 'Hyderabad File Server', 'Server', '10.80.3.3', 'Online', 'Hyderabad'),
    ('H8-SRV-104', 'Coimbatore Backup Server', 'Server', '10.80.4.3', 'Online', 'Coimbatore'),
    ('H8-SRV-105', 'Mumbai Monitoring Server', 'Server', '10.80.5.3', 'Offline', 'Mumbai'),
)


class Command(BaseCommand):
    help = 'Add 15 demonstration devices without changing existing records.'

    @transaction.atomic
    def handle(self, *args, **options):
        created_count = 0
        for device_id, name, device_type, ip, status, location in DEVICES:
            _, created = Device.objects.get_or_create(
                device_id=device_id,
                defaults={
                    'device_name': name,
                    'device_type': device_type,
                    'ip_address': ip,
                    'status': status,
                    'location': location,
                },
            )
            created_count += int(created)
        self.stdout.write(
            f'Created: {created_count}; existing: {len(DEVICES) - created_count}; '
            f'current total: {Device.objects.count()}'
        )
