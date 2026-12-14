/* ==========================================================================
   Upload wizard: Department -> Folder -> Category -> Files
   Files are uploaded sequentially with per-file progress.
   ========================================================================== */
(function (Archive) {
    'use strict';

    var root = document.getElementById('uploadWizard');
    if (!root) return;

    var MAX_BYTES = parseInt(root.dataset.maxMb, 10) * 1024 * 1024;
    var ALLOWED = root.dataset.allowed.split(',');
    var FOLDERS = JSON.parse(document.getElementById('folder-data').textContent || '[]');

    var state = {
        step: 1,
        department: null,   // {id, name}
        folder: null,       // {id|null, name, isNew}
        category: null,     // {id, name}
        files: [],          // [{file, status, progress, message}]
        uploading: false,
        done: false
    };

    var $ = function (id) { return document.getElementById(id); };
    var nextBtn = $('nextBtn'), backBtn = $('backBtn'), uploadBtn = $('uploadBtn'), clearBtn = $('clearBtn');

    /* ---------------- Navigation ---------------- */
    function canAdvance() {
        if (state.step === 1) return !!state.department;
        if (state.step === 2) return !!state.folder;
        if (state.step === 3) return !!state.category;
        return false;
    }

    function go(step) {
        state.step = step;
        root.querySelectorAll('[data-step]').forEach(function (s) {
            s.classList.toggle('hidden', parseInt(s.dataset.step, 10) !== step);
        });
        root.querySelectorAll('[data-step-ind]').forEach(function (s) {
            var n = parseInt(s.dataset.stepInd, 10);
            s.classList.toggle('active', n === step);
            s.classList.toggle('done', n < step);
        });
        if (step === 2) renderFolders();
        updateSummary();
        refreshButtons();
        root.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    function refreshButtons() {
        backBtn.disabled = state.step === 1 || state.uploading || state.done;
        nextBtn.classList.toggle('hidden', state.step === 4);
        nextBtn.disabled = !canAdvance();
        uploadBtn.classList.toggle('hidden', state.step !== 4 || state.done);
        var pending = state.files.filter(function (f) { return f.status === 'ready'; }).length;
        uploadBtn.disabled = !pending || state.uploading;
        uploadBtn.innerHTML = state.uploading ? '<i class="fa-solid fa-circle-notch spin"></i> Uploading…'
            : '<i class="fa-solid fa-upload"></i> Upload ' + (pending ? pending + ' file' + (pending === 1 ? '' : 's') : 'files');
        clearBtn.classList.toggle('hidden', state.step !== 4 || !state.files.length || state.uploading || state.done);
        $('againBtn').classList.toggle('hidden', !state.done);
        $('viewBtn').classList.toggle('hidden', !state.done);
    }

    function updateSummary() {
        root.querySelectorAll('[data-summary="department"]').forEach(function (el) { el.textContent = state.department ? state.department.name : '—'; });
        root.querySelectorAll('[data-summary="folder"]').forEach(function (el) {
            el.textContent = state.folder ? state.folder.name + (state.folder.isNew ? ' (new)' : '') : '—';
        });
        root.querySelectorAll('[data-summary="category"]').forEach(function (el) { el.textContent = state.category ? state.category.name : '—'; });
    }

    nextBtn.addEventListener('click', function () { if (canAdvance()) go(state.step + 1); });
    backBtn.addEventListener('click', function () { if (state.step > 1) go(state.step - 1); });

    /* ---------------- Step 1 & 3: choices ---------------- */
    root.addEventListener('click', function (ev) {
        var choice = ev.target.closest('[data-pick]');
        if (!choice) return;
        var kind = choice.dataset.pick;
        var value = { id: choice.dataset.id, name: choice.dataset.name };
        if (kind === 'department') {
            if (!state.department || state.department.id !== value.id) state.folder = null;
            state.department = value;
        } else if (kind === 'category') {
            state.category = value;
        } else if (kind === 'folder') {
            state.folder = { id: value.id || null, name: value.name, isNew: !value.id };
        }
        choice.parentElement.querySelectorAll('.choice').forEach(function (c) { c.classList.toggle('selected', c === choice); });
        refreshButtons();
    });
    root.addEventListener('dblclick', function (ev) {
        if (ev.target.closest('[data-pick]') && canAdvance() && state.step < 4) go(state.step + 1);
    });

    /* ---------------- Step 2: folders ---------------- */
    var newFolders = {}; // departmentId -> [names]

    function renderFolders() {
        var grid = $('folderGrid');
        var q = ($('folderFilter').value || '').trim().toLowerCase();
        var deptId = state.department ? String(state.department.id) : '';
        var list = FOLDERS.filter(function (f) { return String(f.department_id) === deptId; })
            .map(function (f) { return { id: String(f.id), name: f.name, isNew: false }; });
        (newFolders[deptId] || []).forEach(function (n) { list.unshift({ id: '', name: n, isNew: true }); });
        var shown = list.filter(function (f) { return !q || f.name.toLowerCase().indexOf(q) > -1; });
        if (!shown.length) {
            grid.innerHTML = '<div class="empty" style="grid-column:1/-1;padding:28px"><div class="empty-icon"><i class="fa-regular fa-folder-open"></i></div><h3>' +
                (list.length ? 'No folders match your filter' : 'No folders in this department yet') + '</h3><p>Create a new folder above.</p></div>';
            return;
        }
        grid.innerHTML = shown.map(function (f) {
            var sel = state.folder && state.folder.name === f.name && String(state.folder.id || '') === f.id;
            return '<button type="button" class="choice' + (sel ? ' selected' : '') + '" data-pick="folder" data-id="' + f.id + '" data-name="' + Archive.escape(f.name) + '">' +
                '<span class="folder-glyph"><i class="fa-solid ' + (f.isNew ? 'fa-folder-plus' : 'fa-folder') + '"></i></span>' +
                '<span style="min-width:0"><span class="t d-block truncate">' + Archive.escape(f.name) + '</span><span class="s d-block">' + (f.isNew ? 'Will be created on upload' : 'Existing folder') + '</span></span></button>';
        }).join('');
    }

    $('folderFilter').addEventListener('input', renderFolders);

    function createFolder() {
        var input = $('newFolderName');
        var name = input.value.trim();
        if (!name) { Archive.toast('Enter a folder name', 'warning'); input.focus(); return; }
        var deptId = String(state.department.id);
        var exists = FOLDERS.some(function (f) { return String(f.department_id) === deptId && f.name.toLowerCase() === name.toLowerCase(); }) ||
            (newFolders[deptId] || []).some(function (n) { return n.toLowerCase() === name.toLowerCase(); });
        if (exists) { Archive.toast('A folder named "' + name + '" already exists in this department', 'warning'); return; }
        (newFolders[deptId] = newFolders[deptId] || []).push(name);
        state.folder = { id: null, name: name, isNew: true };
        input.value = '';
        $('folderFilter').value = '';
        renderFolders();
        refreshButtons();
        Archive.toast('Folder "' + name + '" will be created when files are uploaded', 'info');
    }
    $('newFolderBtn').addEventListener('click', createFolder);
    $('newFolderName').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); createFolder(); } });

    /* ---------------- Step 4: files ---------------- */
    var dz = $('dropzone'), input = $('fileInput');
    dz.addEventListener('click', function () { if (!state.uploading && !state.done) input.click(); });
    dz.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); } });
    ['dragenter', 'dragover'].forEach(function (t) { dz.addEventListener(t, function (e) { e.preventDefault(); dz.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (t) { dz.addEventListener(t, function (e) { e.preventDefault(); dz.classList.remove('over'); }); });
    dz.addEventListener('drop', function (e) { if (!state.uploading && !state.done) addFiles(e.dataTransfer.files); });
    input.addEventListener('change', function () { addFiles(input.files); input.value = ''; });

    function addFiles(fileList) {
        var rejected = [];
        Array.prototype.forEach.call(fileList, function (file) {
            var ext = file.name.indexOf('.') > -1 ? file.name.split('.').pop().toLowerCase() : '';
            if (ALLOWED.indexOf(ext) === -1) { rejected.push(file.name + ' (type not allowed)'); return; }
            if (file.size > MAX_BYTES) { rejected.push(file.name + ' (exceeds size limit)'); return; }
            if (state.files.some(function (f) { return f.file.name === file.name && f.file.size === file.size; })) return;
            state.files.push({ file: file, status: 'ready', progress: 0, message: '' });
        });
        if (rejected.length) Archive.toast('Skipped: ' + rejected.join(', '), 'warning', 7000);
        renderQueue();
    }

    function renderQueue() {
        var queue = $('queue');
        queue.classList.toggle('hidden', !state.files.length);
        var total = state.files.reduce(function (s, f) { return s + f.file.size; }, 0);
        $('queueCount').textContent = state.files.length + ' file' + (state.files.length === 1 ? '' : 's');
        $('queueSize').textContent = 'Total ' + Archive.formatBytes(total);
        $('queueList').innerHTML = state.files.map(function (f, i) {
            var icon = { ready: '', uploading: '<i class="fa-solid fa-circle-notch spin text-muted"></i>', ok: '<i class="fa-solid fa-circle-check text-success"></i>', fail: '<i class="fa-solid fa-circle-xmark text-danger"></i>' }[f.status];
            return '<div class="file-row ' + f.status + '">' + Archive.fileIconHtml(f.file.name) +
                '<div class="fr-main"><div class="fr-name">' + Archive.escape(f.file.name) + '</div>' +
                '<div class="fr-sub">' + Archive.formatBytes(f.file.size) + (f.message ? ' · ' + Archive.escape(f.message) : '') + '</div>' +
                (f.status !== 'ready' ? '<div class="bar"><span style="width:' + f.progress + '%"></span></div>' : '') + '</div>' +
                (f.status === 'ready' && !state.uploading ? '<button type="button" class="btn btn-ghost btn-icon" data-remove="' + i + '" title="Remove"><i class="fa-solid fa-xmark"></i></button>' : icon) +
                '</div>';
        }).join('');
        refreshButtons();
    }

    $('queueList').addEventListener('click', function (e) {
        var btn = e.target.closest('[data-remove]');
        if (btn) { state.files.splice(parseInt(btn.dataset.remove, 10), 1); renderQueue(); }
    });
    clearBtn.addEventListener('click', function () { state.files = []; renderQueue(); });

    function uploadOne(item) {
        return new Promise(function (resolve) {
            var fd = new FormData();
            fd.append('file', item.file);
            fd.append('name', item.file.name);
            fd.append('department', state.department.id);
            if (state.folder.id) fd.append('folder_id', state.folder.id);
            else fd.append('folder_name', state.folder.name);
            fd.append('category_id', state.category.id);
            fd.append('data', $('uploadNote').value.trim());
            var conf = $('uploadConfidential');
            if (conf && conf.checked) fd.append('is_confidential', 'on');

            var xhr = new XMLHttpRequest();
            xhr.open('POST', '/upload/');
            xhr.setRequestHeader('X-CSRFToken', Archive.csrf());
            xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
            xhr.upload.onprogress = function (e) {
                if (e.lengthComputable) { item.progress = Math.round(e.loaded * 95 / e.total); renderQueue(); }
            };
            xhr.onload = function () {
                var data = {};
                try { data = JSON.parse(xhr.responseText); } catch (err) { /* non-JSON */ }
                if (xhr.status >= 200 && xhr.status < 300 && data.status === 'success') {
                    item.status = 'ok'; item.progress = 100; item.message = 'Uploaded';
                    if (data.folder_id && state.folder.isNew) {
                        // folder now exists - reuse its id for the remaining files
                        FOLDERS.push({ id: data.folder_id, name: state.folder.name, department_id: state.department.id });
                        state.folder = { id: String(data.folder_id), name: state.folder.name, isNew: false };
                    }
                } else {
                    item.status = 'fail'; item.progress = 100;
                    item.message = data.message || ('Server error ' + xhr.status);
                }
                renderQueue();
                resolve();
            };
            xhr.onerror = function () { item.status = 'fail'; item.progress = 100; item.message = 'Network error'; renderQueue(); resolve(); };
            item.status = 'uploading';
            renderQueue();
            xhr.send(fd);
        });
    }

    uploadBtn.addEventListener('click', function () {
        if (state.uploading) return;
        var pending = state.files.filter(function (f) { return f.status === 'ready'; });
        if (!pending.length) return;
        state.uploading = true;
        refreshButtons();
        var folderName = state.folder.name;
        pending.reduce(function (p, item) { return p.then(function () { return uploadOne(item); }); }, Promise.resolve())
            .then(function () {
                state.uploading = false;
                var ok = state.files.filter(function (f) { return f.status === 'ok'; }).length;
                var failed = state.files.filter(function (f) { return f.status === 'fail'; }).length;
                Archive.post('/upload/complete/', { count: ok, failed: failed, folder: folderName }).catch(function () {});
                if (failed) {
                    Archive.toast(ok + ' uploaded, ' + failed + ' failed. Review the errors below.', 'warning', 7000);
                    // allow retry of failed items
                    state.files.forEach(function (f) { if (f.status === 'fail') { f.status = 'ready'; f.progress = 0; } });
                } else {
                    Archive.toast(ok + ' file' + (ok === 1 ? '' : 's') + ' uploaded to "' + folderName + '"', 'success');
                    state.done = true;
                }
                renderQueue();
            });
    });

    window.addEventListener('beforeunload', function (e) {
        if (state.uploading) { e.preventDefault(); e.returnValue = ''; }
    });

    /* ---------------- Init (supports ?department=&folder= prefill) ---------------- */
    var preDept = root.dataset.preselectDepartment, preFolder = root.dataset.preselectFolder;
    if (preDept) {
        var d = root.querySelector('[data-pick="department"][data-id="' + preDept + '"]');
        if (d) {
            d.click();
            var f = FOLDERS.filter(function (x) { return String(x.id) === preFolder && String(x.department_id) === preDept; })[0];
            if (f) { state.folder = { id: String(f.id), name: f.name, isNew: false }; go(3); return; }
            go(2);
            return;
        }
    }
    go(1);
})(window.Archive);
