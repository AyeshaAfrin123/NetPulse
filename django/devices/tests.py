from io import StringIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .admin import DeviceAdmin
from .models import Device


class DeviceTests(TestCase):
    def setUp(self):
        self.device = Device.objects.create(
            device_id='RTR-101',
            device_name='Branch Router',
            device_type=Device.DeviceType.ROUTER,
            ip_address='192.0.2.10',
            location='Chennai',
        )

    def test_default_status_timestamp_and_string(self):
        self.assertEqual(self.device.status, Device.Status.ONLINE)
        self.assertIsNotNone(self.device.created_at)
        self.assertEqual(str(self.device), 'RTR-101 - Branch Router')

    def test_device_id_is_unique(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Device.objects.create(
                device_id=self.device.device_id,
                device_name='Duplicate',
                device_type=Device.DeviceType.SWITCH,
                ip_address='192.0.2.11',
                location='Chennai',
            )

    def test_invalid_ip_and_choices_are_rejected_by_model_validation(self):
        self.device.ip_address = 'not-an-ip'
        self.device.device_type = 'Firewall'
        with self.assertRaises(ValidationError) as error:
            self.device.full_clean()
        self.assertIn('ip_address', error.exception.message_dict)
        self.assertIn('device_type', error.exception.message_dict)


class DeviceAdminTests(TestCase):
    def test_registration_and_configuration(self):
        model_admin = admin.site.get_model_admin(Device)
        self.assertIsInstance(model_admin, DeviceAdmin)
        self.assertEqual(model_admin.list_display, (
            'device_id', 'device_name', 'device_type', 'ip_address', 'status', 'location',
        ))
        self.assertEqual(model_admin.search_fields, ('device_id', 'device_name', 'ip_address'))
        self.assertEqual(model_admin.list_filter, ('device_type', 'status'))
        self.assertEqual(model_admin.ordering, ('device_id',))

    def test_admin_can_create_a_device(self):
        user = get_user_model().objects.create_superuser(username='admin')
        self.client.force_login(user)
        response = self.client.post(reverse('admin:devices_device_add'), {
            'device_id': 'SW-101',
            'device_name': 'Office Switch',
            'device_type': Device.DeviceType.SWITCH,
            'ip_address': '2001:db8::1',
            'status': Device.Status.OFFLINE,
            'location': 'Office',
            '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Device.objects.filter(device_id='SW-101', status='Offline').exists())

    def test_admin_search_and_filters(self):
        user = get_user_model().objects.create_superuser(username='admin')
        self.client.force_login(user)
        Device.objects.create(device_id='R1', device_name='Chennai router',
                              device_type='Router', ip_address='10.1.1.1',
                              status='Online', location='Chennai')
        Device.objects.create(device_id='S1', device_name='Chennai switch',
                              device_type='Switch', ip_address='10.1.1.2',
                              status='Offline', location='Chennai')
        response = self.client.get(reverse('admin:devices_device_changelist'), {
            'q': 'Chennai', 'device_type__exact': 'Router', 'status__exact': 'Online',
        })
        self.assertContains(response, 'Chennai router')
        self.assertNotContains(response, 'Chennai switch')


class DashboardAndInventoryTests(TestCase):
    def test_empty_dashboard_and_inventory(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['counts'], {
            'total': 0, 'online': 0, 'offline': 0, 'locations': 0,
        })
        self.assertContains(response, reverse('admin:devices_device_add'))
        response = self.client.get(reverse('device_list'))
        self.assertContains(response, 'No devices found.')

    def test_counts_are_from_full_inventory(self):
        Device.objects.create(device_id='R1', device_name='Router', device_type='Router',
                              ip_address='192.168.1.1', status='Online', location='Chennai')
        Device.objects.create(device_id='S1', device_name='Switch', device_type='Switch',
                              ip_address='192.168.1.2', status='Offline', location='Chennai')
        Device.objects.create(device_id='S2', device_name='Server', device_type='Server',
                              ip_address='192.168.1.3', status='Online', location='Mumbai')
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.context['counts'], {
            'total': 3, 'online': 2, 'offline': 1, 'locations': 2,
        })

    def test_inventory_search_and_combined_filters(self):
        Device.objects.create(device_id='RTR-201', device_name='Chennai Edge',
                              device_type='Router', ip_address='192.168.1.1',
                              status='Online', location='South')
        Device.objects.create(device_id='SW-202', device_name='Core Switch',
                              device_type='Switch', ip_address='192.168.1.2',
                              status='Offline', location='Chennai')
        for search in ('rtr-201', 'edge', '192.168.1.1', 'south'):
            with self.subTest(search=search):
                response = self.client.get(reverse('device_list'), {'search': search})
                self.assertContains(response, 'Chennai Edge')
                self.assertNotContains(response, 'Core Switch')
        response = self.client.get(reverse('device_list'), {
            'search': 'chennai', 'device_type': 'Switch', 'status': 'Offline',
        })
        self.assertContains(response, 'Core Switch')
        self.assertNotContains(response, 'Chennai Edge')
        self.assertContains(response, 'name="device_type"')
        response = self.client.get(reverse('device_list'), {'status': 'Online'})
        self.assertContains(response, 'Chennai Edge')
        self.assertNotContains(response, 'Core Switch')
        response = self.client.get(reverse('device_list'), {'search': 'not found'})
        self.assertContains(response, 'No devices found.')

    def test_invalid_filter_is_reported_and_input_is_escaped(self):
        response = self.client.get(reverse('device_list'), {
            'search': '<script>alert(1)</script>', 'status': 'invalid',
        })
        self.assertContains(response, 'Select a valid choice')
        self.assertNotContains(response, '<script>alert(1)</script>')


class SeedDevicesTests(TestCase):
    def test_seed_counts_and_repeatability(self):
        output = StringIO()
        call_command('seed_devices', stdout=output)
        call_command('seed_devices', stdout=output)
        self.assertIn('Created: 15; existing: 0; current total: 15', output.getvalue())
        self.assertIn('Created: 0; existing: 15; current total: 15', output.getvalue())
        self.assertEqual(Device.objects.count(), 15)
        self.assertEqual(Device.objects.filter(status=Device.Status.ONLINE).count(), 11)
        self.assertEqual(Device.objects.filter(status=Device.Status.OFFLINE).count(), 4)
        for device_type in Device.DeviceType.values:
            self.assertEqual(Device.objects.filter(device_type=device_type).count(), 5)
        self.assertEqual(Device.objects.values('location').distinct().count(), 5)
        self.assertEqual(Device.objects.filter(location='Chennai').count(), 3)
        self.assertEqual(Device.objects.filter(device_name__icontains='router').count(), 5)
        for device in Device.objects.all():
            device.full_clean()
        self.assertEqual(self.client.get(reverse('dashboard')).context['counts'], {
            'total': 15, 'online': 11, 'offline': 4, 'locations': 5,
        })

    def test_seed_preserves_existing_records(self):
        original = Device.objects.create(
            device_id='H8-RTR-101', device_name='Learner device', device_type='Server',
            ip_address='192.168.10.8', status='Offline', location='Learner location',
        )
        before = (original.device_name, original.device_type, original.ip_address,
                  original.status, original.location, original.created_at)
        Device.objects.create(
            device_id='CUSTOM-1', device_name='Other device', device_type='Switch',
            ip_address='192.168.10.9', location='Learner location',
        )
        output = StringIO()
        call_command('seed_devices', stdout=output)
        self.assertIn('Created: 14; existing: 1; current total: 16', output.getvalue())
        original.refresh_from_db()
        self.assertEqual(
            (original.device_name, original.device_type, original.ip_address,
             original.status, original.location, original.created_at), before,
        )
        self.assertTrue(Device.objects.filter(device_id='CUSTOM-1').exists())
