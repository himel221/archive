/*
 * Permission grid behaviour (partials/perm_grid.html)
 *  - Create / Edit / Delete / special rights automatically switch on "View"
 *  - switching "View" off clears the whole module row
 *  - quick presets per grid, per row and per column
 *  - live counter, menu preview, per-user difference highlighting
 *  - unsaved-change tracking with a save bar and leave-page warning
 */
(function () {
    'use strict';

    function boxes(scope) { return Array.prototype.slice.call(scope.querySelectorAll('input[type=checkbox]')); }
    function viewBox(row) { return row.querySelector('input[data-action=view]'); }

    function initGrid(grid) {
        if (grid.hasAttribute('data-locked')) return;
        var form = grid.closest('form') || document;
        var all = boxes(grid);
        all.forEach(function (b) { b.dataset.initial = b.checked ? '1' : '0'; });
        var dirty = false;

        function setRow(row, mode) {
            boxes(row).forEach(function (b) {
                b.checked = mode === 'full' || (mode === 'read' && b.dataset.action === 'view');
            });
        }

        function enforce(row, changed) {
            var v = viewBox(row);
            if (!v) return;
            if (changed === v && !v.checked) {
                boxes(row).forEach(function (b) { b.checked = false; });
            } else if (changed !== v && changed.checked) {
                v.checked = true;
            }
        }

        function refresh() {
            var on = 0, changes = 0;
            all.forEach(function (b) {
                if (b.checked) on++;
                if ((b.checked ? '1' : '0') !== b.dataset.initial) changes++;
                if (b.dataset.base !== undefined) {
                    var holder = b.closest('.pg-box, .pg-chip');
                    holder.classList.toggle('is-added', b.checked && b.dataset.base === '0');
                    holder.classList.toggle('is-removed', !b.checked && b.dataset.base === '1');
                }
            });
            grid.querySelectorAll('.pg-row').forEach(function (row) {
                var v = viewBox(row);
                var visible = v && v.checked;
                row.classList.toggle('is-off', !visible);
                var item = form.querySelector('[data-pg-preview] li[data-module="' + row.dataset.module + '"]');
                if (item) {
                    item.hidden = !visible;
                    var rights = item.querySelector('[data-rights]');
                    rights.innerHTML = '';
                    boxes(row).forEach(function (b) {
                        if (!b.checked) return;
                        var s = document.createElement('span');
                        s.textContent = b.dataset.action === 'extra'
                            ? b.parentElement.textContent.trim()
                            : b.dataset.action.charAt(0).toUpperCase() + b.dataset.action.slice(1);
                        rights.appendChild(s);
                    });
                }
            });
            var empty = form.querySelector('[data-pg-empty]');
            if (empty) empty.hidden = on > 0;
            var count = grid.querySelector('[data-pg-count]');
            if (count) count.textContent = on;

            dirty = changes > 0;
            form.querySelectorAll('[data-pg-dirty]').forEach(function (el) {
                el.textContent = changes ? changes + ' unsaved change' + (changes === 1 ? '' : 's') : 'No unsaved changes';
                el.classList.toggle('text-warning', !!changes);
                el.classList.toggle('fw-600', !!changes);
            });
            form.querySelectorAll('[data-pg-save]').forEach(function (el) { el.disabled = !changes; });
            form.querySelectorAll('[data-pg-discard]').forEach(function (el) { el.disabled = !changes; });
        }

        grid.addEventListener('change', function (ev) {
            if (!ev.target.matches('input[type=checkbox]')) return;
            enforce(ev.target.closest('.pg-row'), ev.target);
            refresh();
        });

        grid.addEventListener('click', function (ev) {
            var rowBtn = ev.target.closest('[data-row-set]');
            if (rowBtn) { setRow(rowBtn.closest('.pg-row'), rowBtn.dataset.rowSet); refresh(); return; }

            var preset = ev.target.closest('[data-preset]');
            if (preset) {
                grid.querySelectorAll('.pg-row').forEach(function (row) { setRow(row, preset.dataset.preset); });
                refresh();
                return;
            }

            var col = ev.target.closest('[data-col]');
            if (col) {
                var action = col.dataset.col;
                var colBoxes = grid.querySelectorAll('input[data-action="' + action + '"]');
                var allOn = Array.prototype.every.call(colBoxes, function (b) { return b.checked; });
                colBoxes.forEach(function (b) {
                    b.checked = !allOn;
                    enforce(b.closest('.pg-row'), b);
                });
                refresh();
            }
        });

        form.querySelectorAll('[data-pg-discard]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                all.forEach(function (b) { b.checked = b.dataset.initial === '1'; });
                refresh();
            });
        });
        if (form.addEventListener) {
            form.addEventListener('submit', function () { dirty = false; });
        }
        window.addEventListener('beforeunload', function (e) {
            if (dirty) { e.preventDefault(); e.returnValue = ''; }
        });
        refresh();
    }

    document.querySelectorAll('[data-perm-grid]').forEach(initGrid);
})();
