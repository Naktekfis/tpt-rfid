/*
 * Station on-screen keyboard (html.on-station only; the station has no system keyboard).
 * Opens docked at the bottom when a text field gets focus; fields with
 * inputmode="none" keep their own pad (NIM, PIN).
 */
(function () {
    'use strict';
    if (!document.documentElement.classList.contains('on-station')) return;

    const TYPES = ['text', 'search', 'email', 'url', 'password', 'number', 'tel', ''];
    const ROWS = {
        abc: ['1234567890', 'qwertyuiop', 'asdfghjkl', 'zxcvbnm'],
        sym: ['1234567890', '@#&_-+()/', '.,:;!?\'"*', '=%<>[]'],
    };
    let field = null;
    let shift = false;
    let layout = 'abc';

    const kb = document.createElement('div');
    kb.className = 'vkb';
    kb.setAttribute('role', 'group');
    kb.setAttribute('aria-label', 'Papan ketik');
    kb.hidden = true;

    function esc(c) {
        return c.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
    }
    function key(label, k, cls) {
        return '<button type="button" class="btn ' + (k === 'close' ? 'btn--primary' : 'btn--secondary') + ' vkb__key' + (cls ? ' ' + cls : '') +
            '" data-k="' + esc(k) + '">' + esc(label) + '</button>';
    }
    function render() {
        const rows = ROWS[layout].map(function (row, i) {
            let keys = row.split('').map(function (c) {
                const ch = shift ? c.toUpperCase() : c;
                return key(ch, ch);
            }).join('');
            if (i === 3) keys = key('⇧', 'shift', 'vkb__key--fn' + (shift ? ' is-on' : '')) + keys + key('⌫', 'back', 'vkb__key--fn');
            return '<div class="vkb__row">' + keys + '</div>';
        }).join('');
        kb.innerHTML = rows + '<div class="vkb__row">' +
            key(layout === 'abc' ? '?123' : 'ABC', 'layout', 'vkb__key--fn') +
            key('@', '@') + key('Spasi', ' ', 'vkb__key--space') + key('.', '.') +
            key('Enter', 'enter', 'vkb__key--fn') +
            key('Tutup', 'close', 'vkb__key--fn') + '</div>';
    }

    function wantsKeyboard(el) {
        if (el.tagName === 'TEXTAREA') return !el.readOnly && !el.disabled;
        return el.tagName === 'INPUT' && TYPES.indexOf(el.getAttribute('type') || '') !== -1 &&
            !el.readOnly && !el.disabled && el.getAttribute('inputmode') !== 'none';
    }

    function insert(text) {
        try {
            field.setRangeText(text, field.selectionStart, field.selectionEnd, 'end');
        } catch (e) {  // number/email inputs have no selection API
            field.value += text;
        }
        if (field.maxLength > 0 && field.value.length > field.maxLength) field.value = field.value.slice(0, field.maxLength);
    }
    function backspace() {
        try {
            const s = field.selectionStart;
            const e = field.selectionEnd;
            if (s === e && s > 0) field.setRangeText('', s - 1, s, 'end');
            else field.setRangeText('', s, e, 'end');
        } catch (err) {
            field.value = field.value.slice(0, -1);
        }
    }

    function open(el) {
        field = el;
        // Inside an open modal the keyboard must join its top layer to be tappable.
        const host = el.closest('dialog[open]') || document.body;
        if (kb.parentNode !== host) host.appendChild(kb);
        shift = false;
        layout = 'abc';
        render();
        kb.hidden = false;
        document.body.style.paddingBottom = kb.offsetHeight + 'px';
        // Keep the field above the keyboard.
        const over = el.getBoundingClientRect().bottom - (window.innerHeight - kb.offsetHeight) + 16;
        if (over > 0) window.scrollBy(0, over);
    }
    function close() {
        kb.hidden = true;
        field = null;
        document.body.style.paddingBottom = '';
    }

    function press(e) {
        const b = e.target.closest('[data-k]');
        if (!b || !field) return;
        if (e.type === 'pointerdown') e.preventDefault();  // keep focus (and caret) in the field
        else if (e.detail !== 0) return;  // pointer click already handled on pointerdown
        const k = b.dataset.k;
        if (k === 'close') { field.blur(); return; }
        if (k === 'shift') { shift = !shift; render(); return; }
        if (k === 'layout') { layout = layout === 'abc' ? 'sym' : 'abc'; render(); return; }
        if (k === 'enter') {
            if (field.tagName === 'TEXTAREA') insert('\n');
            else if (field.form) { field.form.requestSubmit(); return; }
            else { field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); return; }
        } else if (k === 'back') backspace();
        else {
            insert(k);
            if (shift) { shift = false; render(); }
        }
        field.dispatchEvent(new Event('input', { bubbles: true }));
    }
    kb.addEventListener('pointerdown', press);
    kb.addEventListener('click', press);

    document.addEventListener('focusin', function (e) {
        if (wantsKeyboard(e.target)) open(e.target);
    });
    // Keys never take focus, so any blur means the user tapped elsewhere.
    document.addEventListener('focusout', function (e) {
        if (e.target === field && !(e.relatedTarget && wantsKeyboard(e.relatedTarget))) close();
    });
    document.addEventListener('close', close, true);  // a dialog closed under the keyboard
})();
