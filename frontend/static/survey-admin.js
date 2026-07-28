// Survey System v1 admin UI (SURVEY_SYSTEM.md, Phase 1): create-survey form
// with dynamic question rows (radio + option labels, or free text), a list
// of existing surveys with an enable/disable toggle, and a simple results
// view (plain-div percentage bars, no chart library) with a text-response
// list. Admin-only page (gated server-side by _is_admin() in
// survey_routes.py); this file assumes it's already behind that gate.
(function () {
    var questionCounter = 0;

    function esc(str) {
        return String(str || '')
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function showStatus(msg, type) {
        var el = document.getElementById('surveyAdminStatus');
        el.textContent = msg;
        el.style.display = 'block';
        el.style.background = type === 'error' ? '#fee' : '#efe';
        el.style.color = type === 'error' ? '#c33' : '#363';
        el.style.border = '1px solid ' + (type === 'error' ? '#fcc' : '#cfc');
    }

    window.addQuestionRow = function () {
        questionCounter += 1;
        var id = questionCounter;
        var container = document.getElementById('questionsContainer');
        var row = document.createElement('div');
        row.className = 'survey-admin-question-row';
        row.dataset.qid = id;
        row.style.cssText = 'border:1px solid #eee; border-radius:8px; padding:12px; margin-bottom:10px;';
        row.innerHTML = [
            '<div style="display:flex; gap:8px; margin-bottom:8px;">',
            '  <input type="text" class="q-text" placeholder="Question text" style="flex:1; padding:8px 10px; border:1px solid var(--color-border,#ddd); border-radius:6px;">',
            '  <select class="q-type" onchange="toggleOptionsVisibility(' + id + ')" style="padding:8px 10px; border:1px solid var(--color-border,#ddd); border-radius:6px;">',
            '    <option value="radio">Multiple choice</option>',
            '    <option value="text">Free text</option>',
            '  </select>',
            '  <button type="button" class="btn btn-secondary" onclick="removeQuestionRow(' + id + ')">Remove</button>',
            '</div>',
            '<div class="q-options" id="qOptions' + id + '">',
            '  <div class="q-options-list"></div>',
            '  <button type="button" class="btn btn-secondary" onclick="addOptionInput(' + id + ')" style="margin-top:6px;">+ Add option</button>',
            '</div>'
        ].join('');
        container.appendChild(row);
        addOptionInput(id);
        addOptionInput(id);
    };

    window.removeQuestionRow = function (id) {
        var row = document.querySelector('.survey-admin-question-row[data-qid="' + id + '"]');
        if (row) row.remove();
    };

    window.toggleOptionsVisibility = function (id) {
        var row = document.querySelector('.survey-admin-question-row[data-qid="' + id + '"]');
        var type = row.querySelector('.q-type').value;
        var optionsDiv = document.getElementById('qOptions' + id);
        optionsDiv.style.display = type === 'radio' ? 'block' : 'none';
    };

    window.addOptionInput = function (id) {
        var list = document.querySelector('#qOptions' + id + ' .q-options-list');
        var wrap = document.createElement('div');
        wrap.style.cssText = 'display:flex; gap:8px; margin-bottom:6px;';
        wrap.innerHTML =
            '<input type="text" class="q-option-input" placeholder="Option label (e.g. Ja)" style="flex:1; padding:6px 10px; border:1px solid var(--color-border,#ddd); border-radius:6px;">' +
            '<button type="button" class="btn btn-secondary" onclick="this.parentElement.remove()">✕</button>';
        list.appendChild(wrap);
    };

    function collectQuestions() {
        var rows = document.querySelectorAll('.survey-admin-question-row');
        var questions = [];
        for (var i = 0; i < rows.length; i++) {
            var row = rows[i];
            var text = row.querySelector('.q-text').value.trim();
            var type = row.querySelector('.q-type').value;
            if (!text) continue;
            var q = { question_text: text, question_type: type, required: true, display_order: i };
            if (type === 'radio') {
                var opts = [];
                row.querySelectorAll('.q-option-input').forEach(function (input) {
                    var v = input.value.trim();
                    if (v) opts.push(v);
                });
                q.options = opts;
            }
            questions.push(q);
        }
        return questions;
    }

    window.saveSurvey = function () {
        var name = document.getElementById('newSurveyName').value.trim();
        var description = document.getElementById('newSurveyDescription').value.trim();
        var enabled = document.getElementById('newSurveyEnabled').checked;
        var questions = collectQuestions();

        if (!name) { showStatus('Survey name is required', 'error'); return; }
        if (!questions.length) { showStatus('At least one question with text is required', 'error'); return; }
        for (var i = 0; i < questions.length; i++) {
            if (questions[i].question_type === 'radio' && (!questions[i].options || questions[i].options.length < 2)) {
                showStatus('Question "' + questions[i].question_text + '" needs at least 2 options', 'error');
                return;
            }
        }

        fetch('/api/admin/surveys', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: name, description: description || null, enabled: enabled, questions: questions })
        })
            .then(function (resp) { return resp.json().then(function (data) { return { ok: resp.ok, data: data }; }); })
            .then(function (result) {
                if (!result.ok) {
                    showStatus(result.data.error || 'Could not create survey', 'error');
                    return;
                }
                showStatus('Survey created successfully', 'success');
                document.getElementById('newSurveyName').value = '';
                document.getElementById('newSurveyDescription').value = '';
                document.getElementById('newSurveyEnabled').checked = false;
                document.getElementById('questionsContainer').innerHTML = '';
                loadSurveys();
            })
            .catch(function () { showStatus('Network error creating survey', 'error'); });
    };

    function loadSurveys() {
        fetch('/api/admin/surveys')
            .then(function (resp) { return resp.json(); })
            .then(function (data) {
                var surveys = data.surveys || [];
                renderSurveyList(surveys);
                renderStatsSelect(surveys);
            })
            .catch(function (err) { console.error('Failed to load surveys:', err); });
    }

    function renderSurveyList(surveys) {
        var container = document.getElementById('surveyList');
        if (!surveys.length) {
            container.innerHTML = '<p style="color:#888;">No surveys yet.</p>';
            return;
        }
        var html = '<table style="width:100%; border-collapse:collapse; font-size:0.9rem;">' +
            '<thead><tr style="background:#f5f5f5;">' +
            '<th style="text-align:left; padding:8px 10px; border-bottom:2px solid #ddd;">Name</th>' +
            '<th style="text-align:left; padding:8px 10px; border-bottom:2px solid #ddd;">Questions</th>' +
            '<th style="text-align:left; padding:8px 10px; border-bottom:2px solid #ddd;">Responses</th>' +
            '<th style="text-align:left; padding:8px 10px; border-bottom:2px solid #ddd;">Status</th>' +
            '<th style="padding:8px 10px; border-bottom:2px solid #ddd;"></th>' +
            '</tr></thead><tbody>';
        surveys.forEach(function (s) {
            html += '<tr style="border-bottom:1px solid #eee;">' +
                '<td style="padding:8px 10px;">' + esc(s.name) + '</td>' +
                '<td style="padding:8px 10px;">' + s.question_count + '</td>' +
                '<td style="padding:8px 10px;">' + s.total_responses + '</td>' +
                '<td style="padding:8px 10px;">' + (s.enabled ? '<span style="color:#16a34a;">✓ Enabled</span>' : '<span style="color:#888;">Disabled</span>') + '</td>' +
                '<td style="padding:8px 10px; text-align:right;">' +
                '<button type="button" class="btn btn-secondary" onclick="toggleSurvey(\'' + s.id + '\', ' + (!s.enabled) + ')">' + (s.enabled ? 'Disable' : 'Enable') + '</button>' +
                '</td></tr>';
        });
        html += '</tbody></table>';
        container.innerHTML = html;
    }

    function renderStatsSelect(surveys) {
        var select = document.getElementById('statsSurveySelect');
        var current = select.value;
        select.innerHTML = '<option value="">Select a survey...</option>' +
            surveys.map(function (s) { return '<option value="' + s.id + '">' + esc(s.name) + '</option>'; }).join('');
        if (current) select.value = current;
    }

    window.toggleSurvey = function (id, newEnabled) {
        fetch('/api/admin/surveys/' + id, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: newEnabled })
        })
            .then(function (resp) { return resp.json(); })
            .then(function () { loadSurveys(); })
            .catch(function () { showStatus('Could not update survey', 'error'); });
    };

    window.loadStats = function (surveyId) {
        var container = document.getElementById('statsContainer');
        if (!surveyId) { container.innerHTML = ''; return; }
        container.innerHTML = 'Loading...';

        fetch('/api/admin/surveys/' + surveyId + '/stats')
            .then(function (resp) { return resp.json(); })
            .then(function (data) { renderStats(data); })
            .catch(function () { container.innerHTML = '<p style="color:#c33;">Could not load stats.</p>'; });
    };

    function renderStats(data) {
        var container = document.getElementById('statsContainer');
        var html = '<p style="color:#888; font-size:0.9rem;">' + data.total_responses + ' household response(s)</p>';

        (data.questions || []).forEach(function (q) {
            html += '<div style="border:1px solid #eee; border-radius:8px; padding:14px; margin-bottom:12px;">';
            html += '<p style="font-weight:600; margin:0 0 10px;">' + esc(q.question_text) + '</p>';

            if (q.type === 'text') {
                if (!q.responses.length) {
                    html += '<p style="color:#888; font-size:0.85rem;">No comments yet.</p>';
                } else {
                    html += '<ul style="margin:0; padding-left:18px; font-size:0.9rem;">';
                    q.responses.forEach(function (r) {
                        html += '<li style="margin-bottom:4px;">' + esc(r) + '</li>';
                    });
                    html += '</ul>';
                }
            } else {
                q.responses.forEach(function (opt) {
                    html += '<div style="margin-bottom:10px;">';
                    html += '<div style="display:flex; justify-content:space-between; font-size:0.85rem; margin-bottom:4px;">' +
                        '<span>' + esc(opt.label) + '</span><span>' + opt.count + ' (' + opt.percentage + '%)</span></div>';
                    html += '<div style="background:var(--color-border,#eee); border-radius:6px; height:14px; overflow:hidden;">' +
                        '<div style="background:var(--color-secondary,#d97706); height:100%; width:' + opt.percentage + '%;"></div></div>';
                    html += '</div>';
                });
                // Optional free-text comments attached to this radio question
                // (survey-modal.js's radio-comment textarea) - stored as
                // answer_text on the same response row as the radio answer.
                if (q.comments && q.comments.length) {
                    html += '<p style="font-weight:600; font-size:0.85rem; margin:12px 0 6px;">Comments</p>';
                    html += '<ul style="margin:0; padding-left:18px; font-size:0.9rem;">';
                    q.comments.forEach(function (c) {
                        html += '<li style="margin-bottom:4px;">' + esc(c) + '</li>';
                    });
                    html += '</ul>';
                }
            }
            html += '</div>';
        });

        container.innerHTML = html;
    }

    loadSurveys();
})();
