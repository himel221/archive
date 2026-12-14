/* ==========================================================================
   Archive explorer: Department -> Category -> Folder -> Documents drill-down.
   Markup contract (see partials/explorer.html):
     [data-explorer]                     root
       [data-explorer-crumbs]            breadcrumb container
       [data-level="departments"]        server-rendered department tiles
       [data-level="dynamic"]            JS-rendered level
         [data-level-title] [data-level-count] [data-level-grid]
     tiles: [data-dept-id][data-dept-name]
   ========================================================================== */
(function (Archive) {
    'use strict';

    function Explorer(root) {
        this.root = root;
        this.crumbs = root.querySelector('[data-explorer-crumbs]');
        this.deptLevel = root.querySelector('[data-level="departments"]');
        this.dynLevel = root.querySelector('[data-level="dynamic"]');
        this.grid = root.querySelector('[data-level-grid]');
        this.title = root.querySelector('[data-level-title]');
        this.count = root.querySelector('[data-level-count]');
        this.backBtn = root.querySelector('[data-level-back]');
        this.state = { deptId: null, deptName: '', category: null, folder: null, docs: [] };
        this.canUpload = root.hasAttribute('data-can-upload');
        this.bind();
        this.renderCrumbs();
    }

    Explorer.prototype.bind = function () {
        var self = this;
        this.root.addEventListener('click', function (ev) {
            var dept = ev.target.closest('[data-dept-id]');
            if (dept) { self.openDepartment(dept.getAttribute('data-dept-id'), dept.getAttribute('data-dept-name')); return; }
            var cat = ev.target.closest('[data-open-category]');
            if (cat) { self.openCategory(cat.getAttribute('data-open-category')); return; }
            var folder = ev.target.closest('[data-open-folder]');
            if (folder) { self.openFolder(folder.getAttribute('data-open-folder')); return; }
            var crumb = ev.target.closest('[data-crumb]');
            if (crumb) { self.goTo(crumb.getAttribute('data-crumb')); }
        });
        if (this.backBtn) this.backBtn.addEventListener('click', function () { self.back(); });
    };

    Explorer.prototype.goTo = function (level) {
        if (level === 'root') return this.showRoot();
        if (level === 'department') return this.openDepartment(this.state.deptId, this.state.deptName, true);
        if (level === 'category') return this.openCategory(this.state.category);
    };

    Explorer.prototype.back = function () {
        if (this.state.folder !== null) return this.openCategory(this.state.category);
        if (this.state.category !== null) return this.openDepartment(this.state.deptId, this.state.deptName, true);
        this.showRoot();
    };

    Explorer.prototype.showRoot = function () {
        this.state = { deptId: null, deptName: '', category: null, folder: null, docs: [] };
        this.deptLevel.classList.remove('hidden');
        this.dynLevel.classList.add('hidden');
        this.renderCrumbs();
    };

    Explorer.prototype.loading = function (label) {
        this.deptLevel.classList.add('hidden');
        this.dynLevel.classList.remove('hidden');
        this.grid.innerHTML = '<div class="empty" style="grid-column:1/-1"><i class="fa-solid fa-circle-notch spin"></i><p class="mt-2">' + Archive.escape(label) + '</p></div>';
    };

    Explorer.prototype.openDepartment = function (id, name, useCache) {
        var self = this;
        this.state.deptId = id; this.state.deptName = name; this.state.category = null; this.state.folder = null;
        this.renderCrumbs();
        if (useCache && this.state.docs.length) { return this.renderCategories(); }
        this.loading('Loading categories…');
        Archive.fetchJSON('/api/documents/?department=' + encodeURIComponent(id)).then(function (data) {
            self.state.docs = data.documents || [];
            self.renderCategories();
        }).catch(function (err) { self.error(err); });
    };

    Explorer.prototype.renderCategories = function () {
        this.deptLevel.classList.add('hidden');
        this.dynLevel.classList.remove('hidden');
        var groups = this.group(this.state.docs, 'category');
        this.setHeader('Categories in ' + this.state.deptName, groups.length);
        if (!groups.length) return this.empty('No documents in this department yet.');
        this.grid.innerHTML = groups.map(function (g) {
            return '<button type="button" class="item-tile" data-open-category="' + Archive.escape(g.key) + '">' +
                '<span class="cat-glyph"><i class="fa-solid fa-tag"></i></span>' +
                '<span class="info"><span class="t d-block">' + Archive.escape(g.key) + '</span>' +
                '<span class="s d-block">' + g.items.length + ' document' + (g.items.length === 1 ? '' : 's') + ' · ' + g.sub + ' folder' + (g.sub === 1 ? '' : 's') + '</span></span>' +
                '<i class="fa-solid fa-chevron-right chev"></i></button>';
        }).join('');
    };

    Explorer.prototype.openCategory = function (category) {
        this.state.category = category; this.state.folder = null;
        this.renderCrumbs();
        var docs = this.state.docs.filter(function (d) { return d.category === category; });
        var groups = this.group(docs, 'folder');
        this.setHeader('Folders in ' + category, groups.length);
        if (!groups.length) return this.empty('No folders in this category.');
        this.grid.innerHTML = groups.map(function (g) {
            return '<button type="button" class="item-tile" data-open-folder="' + Archive.escape(g.key) + '">' +
                '<span class="folder-glyph"><i class="fa-solid fa-folder"></i></span>' +
                '<span class="info"><span class="t d-block">' + Archive.escape(g.key) + '</span>' +
                '<span class="s d-block">' + g.items.length + ' document' + (g.items.length === 1 ? '' : 's') + '</span></span>' +
                '<i class="fa-solid fa-chevron-right chev"></i></button>';
        }).join('');
    };

    Explorer.prototype.openFolder = function (folder) {
        var self = this;
        this.state.folder = folder;
        this.renderCrumbs();
        var docs = this.state.docs.filter(function (d) { return d.category === self.state.category && d.folder === folder; });
        this.setHeader('Documents in ' + folder, docs.length);
        if (!docs.length) return this.empty('This folder is empty.');
        this.grid.innerHTML = docs.map(function (d) {
            return '<button type="button" class="item-tile" data-preview="' + d.id + '">' +
                Archive.fileIconHtml(d.file_ext || d.file_type) +
                '<span class="info"><span class="t d-block" title="' + Archive.escape(d.name) + '">' + Archive.escape(d.name) + '</span>' +
                '<span class="s d-block">' + Archive.escape(d.file_type) + ' · ' + Archive.escape(d.size) + ' · ' + Archive.escape(d.date) + '</span></span>' +
                (d.is_confidential ? '<i class="fa-solid fa-lock text-warning" title="Confidential"></i>' : '<i class="fa-regular fa-eye chev"></i>') +
                '</button>';
        }).join('');
    };

    Explorer.prototype.group = function (docs, key) {
        var map = {}, order = [];
        docs.forEach(function (d) {
            var k = d[key] || 'Uncategorized';
            if (!map[k]) { map[k] = { key: k, items: [], folders: {} }; order.push(k); }
            map[k].items.push(d);
            map[k].folders[d.folder] = 1;
        });
        return order.sort().map(function (k) { var g = map[k]; g.sub = Object.keys(g.folders).length; return g; });
    };

    Explorer.prototype.setHeader = function (title, count) {
        this.title.textContent = title;
        this.count.textContent = count;
    };

    Explorer.prototype.empty = function (msg) {
        this.grid.innerHTML = '<div class="empty" style="grid-column:1/-1"><div class="empty-icon"><i class="fa-regular fa-folder-open"></i></div><h3>' +
            Archive.escape(msg) + '</h3>' + (this.canUpload ? '<a class="btn btn-primary btn-sm" href="/upload/"><i class="fa-solid fa-cloud-arrow-up"></i> Upload documents</a>' : '') + '</div>';
    };

    Explorer.prototype.error = function (err) {
        this.grid.innerHTML = '<div class="empty" style="grid-column:1/-1"><div class="empty-icon" style="background:var(--danger-soft);color:var(--danger)"><i class="fa-solid fa-triangle-exclamation"></i></div><h3>Could not load data</h3><p>' +
            Archive.escape(err.message) + '</p></div>';
        Archive.toast(err.message, 'error');
    };

    Explorer.prototype.renderCrumbs = function () {
        var s = this.state, e = Archive.escape, sep = '<i class="fa-solid fa-chevron-right sep"></i>';
        var html = '<button type="button" data-crumb="root"><i class="fa-solid fa-building"></i> All departments</button>';
        if (s.deptId) html += sep + (s.category !== null ? '<button type="button" data-crumb="department">' + e(s.deptName) + '</button>' : '<span class="current">' + e(s.deptName) + '</span>');
        if (s.category !== null) html += sep + (s.folder !== null ? '<button type="button" data-crumb="category">' + e(s.category) + '</button>' : '<span class="current">' + e(s.category) + '</span>');
        if (s.folder !== null) html += sep + '<span class="current">' + e(s.folder) + '</span>';
        this.crumbs.innerHTML = html;
        if (this.backBtn) this.backBtn.classList.toggle('hidden', !s.deptId);
    };

    document.addEventListener('DOMContentLoaded', function () {
        document.querySelectorAll('[data-explorer]').forEach(function (root) { root._explorer = new Explorer(root); });
    });
})(window.Archive);
