// Survey System v1 (SURVEY_SYSTEM.md): fetches pending surveys for the
// current household on page load, renders them in the #surveyModal (shared
// .pm-overlay/.pm-modal-box structure from base.html), and handles
// dismiss-with-reminder (tracked in localStorage per survey id) and submit.
(function () {
    var STORAGE_KEY = 'mp-survey-dismissed';
    var currentSurvey = null; // the survey object currently shown in the modal
    var pendingSurveys = [];

    function esc(str) {
        return String(str || '')
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function t(key, fallback) {
        if (window.languageManager) {
            var val = window.languageManager.t(key);
            if (val && val !== key) return val;
        }
        return fallback;
    }

    function getDismissed() {
        try {
            return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
        } catch (e) {
            return [];
        }
    }

    function markDismissed(surveyId) {
        var dismissed = getDismissed();
        if (dismissed.indexOf(surveyId) === -1) {
            dismissed.push(surveyId);
            localStorage.setItem(STORAGE_KEY, JSON.stringify(dismissed));
        }
    }

    function renderQuestion(q) {
        var parts = ['<div class="survey-question" style="margin-bottom:18px;">'];
        parts.push('<p style="font-weight:600;margin:0 0 10px;">' + esc(q.question_text) + '</p>');

        if (q.question_type === 'text') {
            parts.push(
                '<textarea data-question-id="' + q.id + '" data-question-type="text" rows="3" ' +
                'placeholder="' + esc(t('survey_comment_placeholder', 'Write a comment here...')) + '" ' +
                'style="width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid var(--color-border,#ddd);border-radius:9px;font-family:inherit;font-size:.95rem;"></textarea>'
            );
        } else {
            parts.push('<div style="display:flex;flex-direction:column;gap:8px;">');
            (q.options || []).forEach(function (opt) {
                var inputId = 'survey-opt-' + opt.id;
                parts.push(
                    '<label for="' + inputId + '" style="display:flex;align-items:center;gap:10px;min-height:44px;padding:6px 10px;border:1px solid var(--color-border,#e5e7eb);border-radius:9px;cursor:pointer;">' +
                    '<input type="radio" id="' + inputId + '" name="survey-q-' + q.id + '" value="' + esc(opt.label) + '" data-question-id="' + q.id + '" data-question-type="radio" style="width:20px;height:20px;">' +
                    '<span>' + esc(opt.label) + '</span>' +
                    '</label>'
                );
            });
            parts.push('</div>');
            // Optional free-text comment beneath the required radio question.
            parts.push(
                '<label style="display:block;margin-top:10px;font-size:.85rem;color:var(--color-text-secondary,#666);">' +
                esc(t('survey_comment_label', 'Comments (optional)')) + '</label>'
            );
            parts.push(
                '<textarea data-question-id="' + q.id + '" data-question-type="radio-comment" rows="2" ' +
                'placeholder="' + esc(t('survey_comment_placeholder', 'Write a comment here...')) + '" ' +
                'style="width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid var(--color-border,#ddd);border-radius:9px;font-family:inherit;font-size:.9rem;margin-top:4px;"></textarea>'
            );
        }
        parts.push('</div>');
        return parts.join('');
    }

    function renderSurvey(survey) {
        currentSurvey = survey;
        document.getElementById('surveyModalTitle').textContent = '📋 ' + survey.name;
        var body = document.getElementById('surveyModalBody');
        body.innerHTML = (survey.description ? '<p style="color:var(--color-text-secondary,#666);margin:0 0 16px;">' + esc(survey.description) + '</p>' : '') +
            survey.questions.map(renderQuestion).join('');
        document.getElementById('surveyModalStatus').textContent = '';
        document.getElementById('surveyModalStatus').className = 'pm-status';
        document.getElementById('surveyModal').classList.add('active');
        document.getElementById('surveyReminderBadge').style.display = 'none';

        // Reset footer in case a PREVIOUS survey in this session ended in
        // the permission-denied state below (submitSurveyModal), which
        // hides the submit button and repurposes "Remind me later" into a
        // plain "Close" - a fresh survey needs both back to their normal
        // submit-flow state.
        var submitBtn = document.getElementById('surveySubmitBtn');
        submitBtn.style.display = '';
        submitBtn.disabled = false;
        var remindBtn = document.getElementById('surveyRemindLaterBtn');
        remindBtn.textContent = t('survey_remind_later', 'Remind me later');
        remindBtn.setAttribute('onclick', 'dismissSurveyModal()');
    }

    function collectResponses() {
        if (!currentSurvey) return null;
        var responses = [];
        var body = document.getElementById('surveyModalBody');

        for (var i = 0; i < currentSurvey.questions.length; i++) {
            var q = currentSurvey.questions[i];
            if (q.question_type === 'text') {
                var ta = body.querySelector('textarea[data-question-id="' + q.id + '"][data-question-type="text"]');
                var text = ta ? ta.value.trim() : '';
                if (!text && q.required) return { error: true };
                if (text) responses.push({ question_id: q.id, answer_text: text });
            } else {
                var checked = body.querySelector('input[name="survey-q-' + q.id + '"]:checked');
                if (!checked && q.required) return { error: true };
                var comment = body.querySelector('textarea[data-question-id="' + q.id + '"][data-question-type="radio-comment"]');
                var commentText = comment ? comment.value.trim() : '';
                if (checked) {
                    responses.push({
                        question_id: q.id,
                        answer_value: checked.value,
                        answer_text: commentText || null
                    });
                } else if (commentText) {
                    responses.push({ question_id: q.id, answer_text: commentText });
                }
            }
        }
        return { responses: responses };
    }

    window.dismissSurveyModal = function () {
        if (currentSurvey) markDismissed(currentSurvey.id);
        document.getElementById('surveyModal').classList.remove('active');
        showReminderBadgeIfPending();
    };

    // Permission-denied close: for a viewer profile that's correctly
    // blocked from submitting (acting_role_can_edit() rejected the
    // request), "Remind me later" is the wrong label/action - it implies
    // the survey will be re-asked once the reminder badge is tapped, but a
    // viewer profile never gains edit rights just by waiting, so there's
    // nothing to remind. This closes the modal the same way dismiss does
    // (marks it dismissed so it doesn't keep popping back up) but without
    // surfacing the "remind me" reminder badge afterward, since re-opening
    // it later would hit the exact same rejection.
    window.closeSurveyModalPermissionDenied = function () {
        if (currentSurvey) markDismissed(currentSurvey.id);
        document.getElementById('surveyModal').classList.remove('active');
    };

    window.reopenSurveyModal = function () {
        if (pendingSurveys.length) renderSurvey(pendingSurveys[0]);
    };

    window.submitSurveyModal = function () {
        if (!currentSurvey) return;
        var collected = collectResponses();
        var statusEl = document.getElementById('surveyModalStatus');
        if (!collected || collected.error) {
            statusEl.textContent = t('survey_required', 'Please answer all required questions');
            statusEl.className = 'pm-status error';
            return;
        }
        if (!collected.responses.length) {
            statusEl.textContent = t('survey_required', 'Please answer all required questions');
            statusEl.className = 'pm-status error';
            return;
        }

        var btn = document.getElementById('surveySubmitBtn');
        btn.disabled = true;

        fetch('/api/survey-response', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ survey_id: currentSurvey.id, responses: collected.responses })
        })
            .then(function (resp) { return resp.json().then(function (data) { return { ok: resp.ok, status: resp.status, data: data }; }); })
            .then(function (result) {
                btn.disabled = false;
                if (!result.ok) {
                    if (result.status === 403) {
                        // Matches the copy/tone acting_role_can_edit()'s other
                        // callers use for viewer-role rejections elsewhere in
                        // the app (menu/pantry routes) - a plain "you don't
                        // have permission" statement, not a retry prompt.
                        statusEl.textContent = t('survey_permission_denied', "You don't have permission to answer this survey.");
                        statusEl.className = 'pm-status error';
                        btn.style.display = 'none';
                        var remindBtn = document.getElementById('surveyRemindLaterBtn');
                        remindBtn.textContent = t('survey_close', 'Close');
                        remindBtn.setAttribute('onclick', 'closeSurveyModalPermissionDenied()');
                        return;
                    }
                    statusEl.textContent = result.data.error || t('survey_error', 'Could not submit response. Please try again.');
                    statusEl.className = 'pm-status error';
                    return;
                }
                markDismissed(currentSurvey.id);
                pendingSurveys = pendingSurveys.filter(function (s) { return s.id !== currentSurvey.id; });

                if (window.pmAlert) {
                    document.getElementById('surveyModal').classList.remove('active');
                    window.pmAlert('🎉', t('survey_thank_you_title', 'Thank you!'), t('survey_thank_you_msg', 'Thanks for your answers!'))
                        .then(function () { showReminderBadgeIfPending(); });
                } else {
                    statusEl.textContent = t('survey_thank_you_msg', 'Thanks for your answers!');
                    statusEl.className = 'pm-status success';
                    setTimeout(function () {
                        document.getElementById('surveyModal').classList.remove('active');
                        showReminderBadgeIfPending();
                    }, 1200);
                }
            })
            .catch(function () {
                btn.disabled = false;
                statusEl.textContent = t('survey_error', 'Could not submit response. Please try again.');
                statusEl.className = 'pm-status error';
            });
    };

    function showReminderBadgeIfPending() {
        var dismissed = getDismissed();
        var stillPending = pendingSurveys.filter(function (s) { return dismissed.indexOf(s.id) !== -1; });
        document.getElementById('surveyReminderBadge').style.display = stillPending.length ? 'block' : 'none';
    }

    function init() {
        var modal = document.getElementById('surveyModal');
        if (!modal) return; // not authenticated / not on a page that includes it

        fetch('/api/my-surveys')
            .then(function (resp) { return resp.ok ? resp.json() : { surveys: [] }; })
            .then(function (data) {
                pendingSurveys = data.surveys || [];
                if (!pendingSurveys.length) return;

                var dismissed = getDismissed();
                var toShow = pendingSurveys.find(function (s) { return dismissed.indexOf(s.id) === -1; });
                if (toShow) {
                    renderSurvey(toShow);
                } else {
                    showReminderBadgeIfPending();
                }
            })
            .catch(function (err) { console.error('Failed to load surveys:', err); });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
