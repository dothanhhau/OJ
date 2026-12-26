(function () {
    'use strict';
    const panel = document.getElementById('practice-run');
    if (!panel) return;
    const form = document.getElementById('problem_submit');
    const language = document.getElementById('id_language');
    const input = panel.querySelector('textarea');
    const button = panel.querySelector('[data-start]');
    const cancel = panel.querySelector('[data-cancel]');
    const output = panel.querySelector('pre');
    let pending = null;
    const headers = {'X-CSRFToken': form.elements.csrfmiddlewaretoken.value, 'Content-Type': 'application/json'};
    function update() {
        button.disabled = !!pending || language.selectedOptions[0]?.dataset.key !== 'CPP17';
    }
    window.jQuery(language).on('change', update);
    update();
    async function api(url, options = {}) {
        const response = await fetch(url, {headers, mode: 'same-origin', ...options});
        const data = await response.json().catch(() => ({}));
        if (!response.ok || response.redirected) {
            throw new Error(data.error || 'Kiểm tra đăng nhập và quyền dự thi.');
        }
        return data;
    }
    cancel.onclick = async () => {
        if (!pending) return;
        try {
            await api(pending, {method: 'DELETE'});
        } catch (err) {
            output.textContent = err.message;
        }
    };
    button.onclick = async () => {
        button.disabled = true;
        output.textContent = 'Đang gửi chương trình…';
        pending = 'sending';
        try {
            const source = window.ace_source.getValue();
            const payload = {language: 'CPP17', source, stdin: input.value};
            const job = await api(panel.dataset.url, {method: 'POST', body: JSON.stringify(payload)});
            pending = job.url;
            for (let i = 0; i < 100; i++) {
                const {state, result} = await api(job.url);
                cancel.hidden = state !== 'queued';
                if (state === 'cancelled') {
                    output.textContent = 'Đã hủy lượt chạy.';
                    return;
                }
                if (state === 'done' || state === 'failed') {
                    const timing = result.wall_ms == null ? '' : ' · ' + result.wall_ms + ' ms';
                    output.textContent = result.status + timing + '\n' + (result.stdout || '') +
                        (result.stderr ? '\nLỗi / cảnh báo\n' + result.stderr : '');
                    return;
                }
                output.textContent = state === 'queued' ? 'Đang chờ máy chạy…' : 'Đang biên dịch và chạy…';
                await new Promise(resolve => setTimeout(resolve, 950));
            }
            output.textContent = 'Hết thời gian chờ. Hãy báo giáo viên kiểm tra máy chạy.';
        } catch (err) {
            output.textContent = 'Không chạy được. ' + err.message;
        } finally {
            pending = null;
            cancel.hidden = true;
            update();
        }
    };
})();
