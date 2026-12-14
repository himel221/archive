from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import password_validators_help_texts, validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from ..audit import diff_fields, log_activity
from ..models import AuditLog, LoginLog, Notification, get_user_profile
from ..permissions import build_grid, get_user_permissions, visible_modules
from ..utils import is_ajax, paginate

MAX_AVATAR_BYTES = 5 * 1024 * 1024
AVATAR_TYPES = {'image/jpeg', 'image/png', 'image/gif', 'image/webp'}


# ============================================
# SETTINGS PAGE
# ============================================
@login_required
def settings_view(request):
    profile = get_user_profile(request.user)
    perms = get_user_permissions(request.user)
    context = {
        'page_title': 'My Account',
        'nav': 'settings',
        'profile': profile,
        'active_tab': request.GET.get('tab', 'profile'),
        'login_history': LoginLog.objects.filter(user=request.user)[:15],
        'my_activity': AuditLog.objects.filter(user=request.user)[:15],
        'password_help': password_validators_help_texts(),
        'notifications': Notification.objects.filter(user=request.user, is_read=False)[:20],
        'perm_grid': build_grid(perms, locked=True),
        'visible': visible_modules(perms),
    }
    return render(request, 'archive_app/settings.html', context)


@require_POST
@login_required
def update_profile(request):
    user = request.user
    profile = get_user_profile(user)
    first_name = request.POST.get('first_name', '').strip()
    last_name = request.POST.get('last_name', '').strip()
    email = request.POST.get('email', '').strip()

    errors = []
    if not first_name:
        errors.append('First name is required.')
    try:
        validate_email(email)
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            errors.append('That email address is already used by another account.')
    except ValidationError:
        errors.append('Please enter a valid email address.')

    if errors:
        if is_ajax(request):
            return JsonResponse({'status': 'error', 'message': ' '.join(errors)}, status=400)
        for e in errors:
            messages.error(request, e)
        return redirect('/settings/?tab=profile')

    user_vals = {'first_name': first_name[:150], 'last_name': last_name[:150], 'email': email}
    profile_vals = {
        'phone': request.POST.get('phone', '').strip()[:20] or None,
        'designation': request.POST.get('designation', '').strip()[:100] or None,
    }
    changes = {**diff_fields(user, user_vals), **diff_fields(profile, profile_vals)}
    for k, v in user_vals.items():
        setattr(user, k, v)
    user.save()
    for k, v in profile_vals.items():
        setattr(profile, k, v)
    profile.save()

    if changes:
        log_activity(request, 'UPDATE', module='Account', obj=user, description='Updated own profile', changes=changes)
    if is_ajax(request):
        return JsonResponse({'status': 'success', 'message': 'Profile updated successfully.'})
    messages.success(request, 'Profile updated successfully.')
    return redirect('/settings/?tab=profile')


@require_POST
@login_required
def upload_profile_picture(request):
    file = request.FILES.get('profile_picture')
    if not file:
        return JsonResponse({'status': 'error', 'message': 'No file provided.'}, status=400)
    if file.content_type not in AVATAR_TYPES:
        return JsonResponse({'status': 'error', 'message': 'Please upload a JPG, PNG, GIF or WEBP image.'}, status=400)
    if file.size > MAX_AVATAR_BYTES:
        return JsonResponse({'status': 'error', 'message': 'Image is too large (max 5 MB).'}, status=400)
    try:
        from PIL import Image
        Image.open(file).verify()
        file.seek(0)
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'The file is not a valid image.'}, status=400)

    profile = get_user_profile(request.user)
    if profile.profile_picture:
        profile.profile_picture.delete(save=False)
    profile.profile_picture = file
    profile.save()
    log_activity(request, 'UPDATE', module='Account', obj=request.user, description='Changed profile picture')
    return JsonResponse({'status': 'success', 'message': 'Profile picture updated.',
                         'image_url': profile.profile_picture.url})


@require_POST
@login_required
def remove_profile_picture(request):
    profile = get_user_profile(request.user)
    if not profile.profile_picture:
        return JsonResponse({'status': 'error', 'message': 'No profile picture to remove.'}, status=400)
    profile.profile_picture.delete(save=False)
    profile.profile_picture = None
    profile.save()
    log_activity(request, 'UPDATE', module='Account', obj=request.user, description='Removed profile picture')
    return JsonResponse({'status': 'success', 'message': 'Profile picture removed.'})


# ============================================
# PASSWORD
# ============================================
@sensitive_post_parameters('current_password', 'new_password', 'confirm_password')
@login_required
def change_password(request):
    user = request.user
    profile = get_user_profile(user)
    forced = profile.must_change_password

    if request.method == 'POST':
        current = request.POST.get('current_password', '')
        new = request.POST.get('new_password', '')
        confirm = request.POST.get('confirm_password', '')
        errors = []
        if not user.check_password(current):
            errors.append('Your current password is incorrect.')
        if new != confirm:
            errors.append('The new passwords do not match.')
        elif new == current:
            errors.append('The new password must be different from the current one.')
        else:
            try:
                validate_password(new, user=user)
            except ValidationError as exc:
                errors.extend(exc.messages)

        if errors:
            log_activity(request, 'PASSWORD_CHANGE', module='Account', obj=user, status='FAILED',
                         description='Password change rejected: ' + errors[0])
            for e in errors:
                messages.error(request, e)
        else:
            user.set_password(new)
            user.save()
            update_session_auth_hash(request, user)  # keep this session signed in
            profile.must_change_password = False
            profile.password_changed_at = timezone.now()
            profile.save(update_fields=['must_change_password', 'password_changed_at'])
            log_activity(request, 'PASSWORD_CHANGE', module='Account', obj=user, description='Password changed')
            Notification.objects.create(user=user, notification_type='INFO',
                                        message='Your password was changed. If this was not you, contact IT security immediately.')
            messages.success(request, 'Your password has been changed.')
            return redirect('/dashboard/' if forced else '/settings/?tab=security')
        if not forced:
            return redirect('/settings/?tab=security')

    if not forced and request.method == 'GET':
        return redirect('/settings/?tab=security')
    return render(request, 'archive_app/password_change.html', {
        'page_title': 'Change Password', 'forced': forced, 'password_help': password_validators_help_texts(),
    })


# ============================================
# NOTIFICATIONS
# ============================================
@login_required
def notifications_view(request):
    qs = Notification.objects.filter(user=request.user)
    if request.GET.get('filter') == 'unread':
        qs = qs.filter(is_read=False)
    return render(request, 'archive_app/notifications.html', {
        'page_title': 'Notifications', 'nav': 'notifications', 'page': paginate(request, qs, 20),
        'filter': request.GET.get('filter', 'all'),
    })


@require_POST
@login_required
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, id=notification_id, user=request.user)
    notification.mark_as_read()
    if is_ajax(request):
        return JsonResponse({'status': 'success',
                             'unread': Notification.objects.filter(user=request.user, is_read=False).count()})
    return redirect(notification.link or '/notifications/')


@require_POST
@login_required
def mark_all_notifications_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True, read_at=timezone.now())
    if is_ajax(request):
        return JsonResponse({'status': 'success', 'unread': 0})
    messages.success(request, 'All notifications marked as read.')
    return redirect(request.POST.get('next') or '/notifications/')
