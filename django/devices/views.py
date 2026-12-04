from django import forms
from django.db.models import Count, Q
from django.shortcuts import render

from .models import Device


class DeviceFilterForm(forms.Form):
    search = forms.CharField(required=False, label='Search')
    device_type = forms.ChoiceField(
        required=False, label='Device type',
        choices=[('', 'All types'), *Device.DeviceType.choices],
    )
    status = forms.ChoiceField(
        required=False, label='Status',
        choices=[('', 'All statuses'), *Device.Status.choices],
    )


def dashboard(request):
    counts = Device.objects.aggregate(
        total=Count('pk'),
        online=Count('pk', filter=Q(status=Device.Status.ONLINE)),
        offline=Count('pk', filter=Q(status=Device.Status.OFFLINE)),
        locations=Count('location', distinct=True),
    )
    return render(request, 'devices/dashboard.html', {'counts': counts})


def device_list(request):
    form = DeviceFilterForm(request.GET)
    devices = Device.objects.order_by('device_id')
    if form.is_valid():
        search = form.cleaned_data['search']
        if search:
            devices = devices.filter(
                Q(device_name__icontains=search)
                | Q(device_id__icontains=search)
                | Q(ip_address__icontains=search)
                | Q(location__icontains=search)
            )
        if form.cleaned_data['device_type']:
            devices = devices.filter(device_type=form.cleaned_data['device_type'])
        if form.cleaned_data['status']:
            devices = devices.filter(status=form.cleaned_data['status'])
    else:
        devices = devices.none()
    return render(request, 'devices/device_list.html', {'devices': devices, 'form': form})
