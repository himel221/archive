/* ==========================================================================
   Digital Archive — core client library
   Exposes a single global `Archive` namespace used by every page.
   ========================================================================== */
(function (window, document) {
    'use strict';

    var Archive = window.Archive = window.Archive || {};

    /* ---------- Helpers ---------- */
    Archive.csrf = function () {
        var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        if (m) return decodeURIComponent(m[1]);
        var el = document.querySelector('[name=csrfmiddlewaretoken]');
        return el ? el.value : '';
    };

    Archive.escape = function (value) {
        return String(value === null || value === undefined ? '' : value)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    };

    Archive.formatBytes = function (bytes) {
        if (!bytes) return '0 B';
        var units = ['B', 'KB', 'MB', 'GB'];
        var i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
        return (bytes / Math.pow(1024, i)).toFixed(i ? 1 : 0) + ' ' + units[i];
    };

    var FILE_KINDS = {
        pdf: ['pdf', 'fa-file-pdf'],
        jpg: ['image', 'fa-file-image'], jpeg: ['image', 'fa-file-image'], png: ['image', 'fa-file-image'],
        gif: ['image', 'fa-file-image'], webp: ['image', 'fa-file-image'],
        mp4: ['video', 'fa-file-video'], mp3: ['audio', 'fa-file-audio'],
        doc: ['word', 'fa-file-word'], docx: ['word', 'fa-file-word'],
        xls: ['excel', 'fa-file-excel'], xlsx: ['excel', 'fa-file-excel'],
        ppt: ['ppt', 'fa-file-powerpoint'], pptx: ['ppt', 'fa-file-powerpoint'],
        txt: ['text', 'fa-file-lines'], csv: ['text', 'fa-file-csv']
    };
    Archive.fileKind = function (typeOrName) {
        var ext = String(typeOrName || '').split('.').pop().toLowerCase();
        return FILE_KINDS[ext] || ['', 'fa-file'];
    };
    Archive.fileIconHtml = function (typeOrName, extra) {
        var k = Archive.fileKind(typeOrName);
        return '<span class="file-icon ' + k[0] + ' ' + (extra || '') + '"><i class="fa-solid ' + k[1] + '"></i></span>';
    };

    Archive.fetchJSON = function (url, options) {
        options = options || {};
        options.credentials = 'same-origin';
        options.headers = Object.assign({ 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
            options.headers || {});
        if (options.method && options.method !== 'GET') options.headers['X-CSRFToken'] = Archive.csrf();
        return fetch(url, options).then(function (res) {
            return res.json().catch(function () { return {}; }).then(function (data) {
                if (res.status === 401) { window.location.href = '/login/?next=' + encodeURIComponent(location.pathname); }
                if (!res.ok) {
                    var err = new Error(data.message || ('Request failed (' + res.status + ')'));
                    err.status = res.status; err.data = data;
                    throw err;
                }
                return data;
            });
        });
    };

    Archive.post = function (url, data) {
        var body = data instanceof FormData ? data : new URLSearchParams(data || {});
        return Archive.fetchJSON(url, { method: 'POST', body: body });
    };

    /* ---------- Toasts ---------- */
    var ICONS = { success: 'fa-circle-check', error: 'fa-circle-exclamation', warning: 'fa-triangle-exclamation', info: 'fa-circle-info' };
    Archive.toast = function (message, type, timeout) {
        type = type || 'info';
        var stack = document.querySelector('.toast-stack');
        if (!stack) { stack = document.createElement('div'); stack.className = 'toast-stack'; document.body.appendChild(stack); }
        var el = document.createElement('div');
        el.className = 'toast ' + type;
        el.setAttribute('role', type === 'error' ? 'alert' : 'status');
        el.innerHTML = '<i class="fa-solid ' + (ICONS[type] || ICONS.info) + '"></i><div>' + Archive.escape(message) + '</div>';
        stack.appendChild(el);
        setTimeout(function () { el.classList.add('out'); setTimeout(function () { el.remove(); }, 220); }, timeout || 4000);
    };

    /* ---------- Modals ---------- */
    Archive.openModal = function (id) {
        var m = typeof id === 'string' ? document.getElementById(id) : id;
        if (!m) return;
        m.classList.add('open');
        document.body.style.overflow = 'hidden';
        var focusable = m.querySelector('[autofocus], input:not([type=hidden]), select, textarea, button');
        if (focusable) setTimeout(function () { focusable.focus(); }, 50);
    };
    Archive.closeModal = function (id) {
        var m = typeof id === 'string' ? document.getElementById(id) : id;
        if (!m) return;
        m.classList.remove('open');
        if (!document.querySelector('.modal.open')) document.body.style.overflow = '';
        m.dispatchEvent(new CustomEvent('modal:closed'));
    };

    /* ---------- Confirm dialog ---------- */
    Archive.confirm = function (opts) {
        return new Promise(function (resolve) {
            var modal = document.getElementById('confirmModal');
            if (!modal) { resolve(window.confirm(opts.message || 'Are you sure?')); return; }
            modal.querySelector('[data-confirm-title]').textContent = opts.title || 'Please confirm';
            modal.querySelector('[data-confirm-message]').textContent = opts.message || 'Are you sure?';
            var ok = modal.querySelector('[data-confirm-ok]');
            ok.textContent = opts.confirmText || 'Confirm';
            ok.className = 'btn ' + (opts.variant === 'primary' ? 'btn-primary' : 'btn-danger');
            modal.querySelector('.confirm-icon').style.display = opts.variant === 'primary' ? 'none' : '';
            var done = function (value) {
                ok.removeEventListener('click', onOk);
                modal.removeEventListener('modal:closed', onClose);
                Archive.closeModal(modal);
                resolve(value);
            };
            var onOk = function () { done(true); };
            var onClose = function () { resolve(false); };
            ok.addEventListener('click', onOk);
            modal.addEventListener('modal:closed', onClose, { once: true });
            Archive.openModal(modal);
        });
    };

    /* ---------- Document preview (shared by dashboard, documents, folders) ---------- */
    Archive.preview = function (docId) {
        var modal = document.getElementById('previewModal');
        if (!modal) { window.location.href = '/documents/' + docId + '/'; return; }
        var title = modal.querySelector('[data-preview-title]');
        var body = modal.querySelector('[data-preview-body]');
        var foot = modal.querySelector('[data-preview-actions]');
        title.textContent = 'Loading…';
        body.innerHTML = '<div class="empty"><i class="fa-solid fa-circle-notch spin"></i><p class="mt-2">Retrieving document…</p></div>';
        foot.innerHTML = '';
        Archive.openModal(modal);

        Archive.fetchJSON('/api/document-content/' + docId + '/').then(function (data) {
            var d = data.document, e = Archive.escape, src = '/api/download/' + d.id + '/';
            var ext = (d.file_ext || '').toLowerCase();
            title.textContent = d.name;
            var stage;
            if (d.has_file && ['jpg', 'jpeg', 'png', 'gif', 'webp'].indexOf(ext) > -1) {
                stage = '<img src="' + src + '" alt="' + e(d.name) + '">';
            } else if (d.has_file && ext === 'pdf') {
                stage = '<iframe src="' + src + '#toolbar=1" title="' + e(d.name) + '"></iframe>';
            } else if (d.has_file && ext === 'mp4') {
                stage = '<video controls preload="metadata" src="' + src + '"></video>';
            } else if (d.has_file && ext === 'mp3') {
                stage = '<div class="preview-placeholder"><audio controls src="' + src + '"></audio></div>';
            } else if (['txt', 'csv'].indexOf(ext) > -1 && d.content) {
                stage = '<pre>' + e(d.content) + '</pre>';
            } else {
                stage = '<div class="preview-placeholder">' + Archive.fileIconHtml(ext || d.file_type, 'lg') +
                    '<p class="mt-3 fw-600" style="color:var(--text)">Preview not available for this file type</p>' +
                    '<p class="text-sm mt-1">Download the file to open it in its native application.</p></div>';
            }
            body.innerHTML =
                '<div class="preview-stage">' + stage + '</div>' +
                '<dl class="meta-list">' +
                '<div><dt>Department</dt><dd>' + e(d.department || '—') + '</dd></div>' +
                '<div><dt>Category</dt><dd>' + e(d.category) + '</dd></div>' +
                '<div><dt>Folder</dt><dd>' + e(d.folder) + '</dd></div>' +
                '<div><dt>File type</dt><dd>' + e(d.file_type || '—') + ' · ' + e(d.size) + '</dd></div>' +
                '<div><dt>Uploaded by</dt><dd>' + e(d.uploaded_by) + '</dd></div>' +
                '<div><dt>Uploaded</dt><dd>' + e(d.uploaded_at) + '</dd></div>' +
                '</dl>' +
                (d.data ? '<div class="description-box mt-4">' + e(d.data) + '</div>' : '') +
                (d.is_confidential ? '<div class="alert alert-warning mt-4" style="margin-bottom:0"><i class="fa-solid fa-lock"></i><div class="alert-body"><strong>Confidential.</strong> Handle according to the information security policy.</div></div>' : '');
            foot.innerHTML =
                '<a class="btn btn-secondary" href="/documents/' + d.id + '/"><i class="fa-solid fa-circle-info"></i> Details</a>' +
                (d.has_file && d.can_download ? '<a class="btn btn-primary" href="' + src + '?download=1"><i class="fa-solid fa-download"></i> Download</a>' : '');
        }).catch(function (err) {
            title.textContent = 'Unable to open document';
            body.innerHTML = '<div class="empty"><div class="empty-icon" style="background:var(--danger-soft);color:var(--danger)"><i class="fa-solid fa-triangle-exclamation"></i></div><h3>' +
                Archive.escape(err.message) + '</h3></div>';
        });
    };

    /* ---------- Theme ---------- */
    Archive.setTheme = function (theme) {
        document.documentElement.setAttribute('data-theme', theme);
        try { localStorage.setItem('archive-theme', theme); } catch (e) { /* ignore */ }
        document.querySelectorAll('[data-theme-icon]').forEach(function (i) {
            i.className = 'fa-solid ' + (theme === 'dark' ? 'fa-sun' : 'fa-moon');
        });
        document.querySelectorAll('[data-theme-switch]').forEach(function (s) { s.checked = theme === 'dark'; });
    };

    /* ---------- Wiring ---------- */
    function closeDropdowns(except) {
        document.querySelectorAll('.dropdown.open').forEach(function (d) { if (d !== except) d.classList.remove('open'); });
    }

    document.addEventListener('click', function (ev) {
        var t = ev.target;

        var toggle = t.closest('[data-dropdown-toggle]');
        if (toggle) {
            var dd = toggle.closest('.dropdown');
            closeDropdowns(dd);
            dd.classList.toggle('open');
            ev.preventDefault();
            return;
        }
        if (!t.closest('.dropdown-menu')) closeDropdowns();

        var opener = t.closest('[data-modal-open]');
        if (opener) { ev.preventDefault(); Archive.openModal(opener.getAttribute('data-modal-open')); return; }
        var closer = t.closest('[data-modal-close]');
        if (closer) { ev.preventDefault(); Archive.closeModal(closer.closest('.modal')); return; }
        if (t.classList && t.classList.contains('modal')) { Archive.closeModal(t); return; }

        var prev = t.closest('[data-preview]');
        if (prev) { ev.preventDefault(); ev.stopPropagation(); Archive.preview(prev.getAttribute('data-preview')); return; }

        var row = t.closest('[data-href]');
        if (row && !t.closest('a, button, input, form, label, select')) { window.location.href = row.getAttribute('data-href'); return; }

        if (t.closest('[data-sidebar-toggle]')) {
            document.querySelector('.sidebar').classList.toggle('open');
            document.querySelector('.sidebar-backdrop').classList.toggle('open');
            return;
        }
        if (t.classList && t.classList.contains('sidebar-backdrop')) {
            document.querySelector('.sidebar').classList.remove('open');
            t.classList.remove('open');
            return;
        }
        if (t.closest('[data-theme-toggle]')) {
            Archive.setTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
            return;
        }
        var alertClose = t.closest('.alert-close');
        if (alertClose) { alertClose.closest('.alert').remove(); return; }

        var notif = t.closest('[data-notification]');
        if (notif && notif.classList.contains('unread')) {
            Archive.post('/api/notification/' + notif.getAttribute('data-notification') + '/read/').then(function (r) {
                notif.classList.remove('unread');
                updateNotifCount(r.unread);
            }).catch(function () { /* navigation continues */ });
        }

        var markAll = t.closest('[data-mark-all-read]');
        if (markAll) {
            ev.preventDefault();
            Archive.post('/notifications/read-all/').then(function () {
                document.querySelectorAll('[data-notification].unread').forEach(function (n) { n.classList.remove('unread'); });
                updateNotifCount(0);
                Archive.toast('All notifications marked as read', 'success');
            });
        }
    });

    function updateNotifCount(n) {
        document.querySelectorAll('[data-notif-count]').forEach(function (el) {
            el.textContent = n > 99 ? '99+' : n;
            el.classList.toggle('hidden', !n);
        });
    }

    // Forms with data-confirm get a styled confirmation dialog.
    document.addEventListener('submit', function (ev) {
        var form = ev.target;
        if (form.hasAttribute('data-confirm') && !form.dataset.confirmed) {
            ev.preventDefault();
            Archive.confirm({
                title: form.getAttribute('data-confirm-title') || 'Please confirm',
                message: form.getAttribute('data-confirm'),
                confirmText: form.getAttribute('data-confirm-button') || 'Confirm',
                variant: form.getAttribute('data-confirm-variant') || 'danger'
            }).then(function (ok) {
                if (ok) { form.dataset.confirmed = '1'; form.requestSubmit ? form.requestSubmit() : form.submit(); }
            });
            return;
        }
        // Prevent double submission
        var btn = ev.submitter && ev.submitter.form === form ? ev.submitter : form.querySelector('button[type=submit]:not([form])');
        if (btn && !btn.hasAttribute('data-no-busy') && !form.hasAttribute('data-no-busy')) {
            setTimeout(function () { btn.disabled = true; btn.dataset.label = btn.innerHTML; btn.innerHTML = '<i class="fa-solid fa-circle-notch spin"></i> ' + (btn.getAttribute('data-busy') || 'Please wait…'); }, 0);
        }
    });

    document.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') {
            var open = document.querySelectorAll('.modal.open');
            if (open.length) Archive.closeModal(open[open.length - 1]);
            closeDropdowns();
        }
        if (ev.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
            var s = document.getElementById('globalSearch');
            if (s) { ev.preventDefault(); s.focus(); }
        }
    });

    document.addEventListener('DOMContentLoaded', function () {
        Archive.setTheme(document.documentElement.getAttribute('data-theme') || 'light');
        // Auto-dismiss success/info flash messages
        document.querySelectorAll('.alert[data-autodismiss]').forEach(function (a) {
            setTimeout(function () { a.style.transition = 'opacity .3s'; a.style.opacity = '0'; setTimeout(function () { a.remove(); }, 300); }, 6000);
        });
    });

    // Restore buttons if the page is shown from bfcache
    window.addEventListener('pageshow', function () {
        document.querySelectorAll('button[data-label]').forEach(function (b) { b.disabled = false; b.innerHTML = b.dataset.label; });
    });
})(window, document);
