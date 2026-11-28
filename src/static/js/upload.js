/**
 * Upload page — file list management and AJAX form submission.
 */
(function () {
  'use strict';

  window.initUploadPage = function () {
    var fileInput = document.getElementById('files');
    var fileList = document.getElementById('selected-files-list');
    var form = document.getElementById('unified-form');
    var selectedFiles = [];
    var MAX_FILES = 5;
    // Files chosen but not submitted for 30 s play the waiting loop.
    // Any activity restarts the countdown, and the next input ends the
    // loop in mascot.js (docs/MASCOTS.md section 7).
    var FILES_WAITING_MS = 30000;
    var waitingTimer = null;
    var submitted = false;

    function armWaiting() {
      clearTimeout(waitingTimer);
      if (submitted || selectedFiles.length === 0) return;
      waitingTimer = setTimeout(function () {
        window._mascotEvent('files_waiting');
      }, FILES_WAITING_MS);
    }

    function renderFileList() {
      fileList.innerHTML = '';
      if (selectedFiles.length === 0) return;
      selectedFiles.forEach(function (file, index) {
        var li = document.createElement('li');
        li.className = 'file-item d-flex justify-content-between align-items-center p-2 mb-2';
        var itemHtml =
          '<span class="text-truncate">' +
          '\uD83D\uDCC4 ' + file.name +
          ' <small class="text-muted">(' + (file.size / 1024).toFixed(1) + ' KB)</small></span>' +
          '<button type="button" class="btn btn-sm btn-outline-danger ms-2 remove-btn" data-index="' + index + '">\u2716</button>';
        li.innerHTML = (typeof DOMPurify !== 'undefined')
          ? DOMPurify.sanitize(itemHtml)
          : itemHtml;
        fileList.appendChild(li);
      });
      document.querySelectorAll('.remove-btn').forEach(function (btn) {
        btn.addEventListener('click', function (e) {
          var idx = parseInt(e.currentTarget.dataset.index);
          selectedFiles.splice(idx, 1);
          if (selectedFiles.length < MAX_FILES) {
            fileInput.disabled = false;
            fileInput.title = '';
          }
          renderFileList();
          armWaiting();
        });
      });
    }

    // Activity restarts the waiting countdown; no files (or a submit)
    // leaves no timer armed.
    var activityEvents = ['mousemove', 'keydown', 'pointerdown', 'scroll',
                          'touchstart'];
    for (var ai = 0; ai < activityEvents.length; ai++) {
      document.addEventListener(activityEvents[ai], armWaiting);
    }

    fileInput.addEventListener('change', function (e) {
      var newFiles = Array.from(e.target.files);
      newFiles.forEach(function (file) {
        var exists = selectedFiles.some(function (f) {
          return f.name === file.name && f.size === file.size;
        });
        if (!exists && selectedFiles.length < MAX_FILES) {
          selectedFiles.push(file);
        }
      });
      if (selectedFiles.length >= MAX_FILES) {
        fileInput.disabled = true;
        fileInput.title = 'Maximum ' + MAX_FILES + ' files reached';
      }
      renderFileList();
      fileInput.value = '';
      if (newFiles.length > 0) {
        window._mascotEvent('files_selected');
        armWaiting();
      }
    });

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var goalInput = document.getElementById('learning_goal');
      if (!goalInput.value.trim()) {
        goalInput.focus();
        return;
      }
      if (selectedFiles.length === 0) {
        fileInput.focus();
        return;
      }
      submitted = true;
      clearTimeout(waitingTimer);
      // Acknowledge first; the stage loops take over from the poll
      // (docs/MASCOTS.md section 7).
      window._mascotEvent('upload_submitted');
      var submitBtn = form.querySelector('button[type="submit"]');
      submitBtn.disabled = true;
      submitBtn.textContent = 'Processing...';
      var taskId = window.generateTaskId();
      window.setBubblePersistent('Receiving your study materials...');
      window.showBubbleBar(0);
      // Phase 0: persist so a refresh resumes the poll instead of dying.
      window.saveBackgroundTask('process', taskId);
      var formData = new FormData();
      formData.append('learning_goal', goalInput.value.trim());
      formData.append('task_id', taskId);
      selectedFiles.forEach(function (file) {
        formData.append('files', file);
      });
      fetch(form.action, { method: 'POST', body: formData, keepalive: true })
        .then(function (response) {
          if (response.ok) {
            var ct = (response.headers.get('content-type') || '');
            if (ct.indexOf('application/json') !== -1) {
              return response.json().then(function (data) {
                if (data.redirect) {
                  window.clearBackgroundTask();
                  window.location.href = data.redirect;
                } else if (data.resumed && data.task_id) {
                  // Singleflight: our double-click lost to an identical
                  // in-flight pipeline — follow it instead of running two.
                  window.stopProcessProgressPoll();
                  window.saveBackgroundTask('process', data.task_id);
                  window.setBubblePersistent('A job is already running — following it...');
                  window.resumeBackgroundTask();
                } else if (data.error) {
                  window.clearBackgroundTask();
                  window._mascotTalk(data.error,
                    { functional: true, error: true, event: 'error_message' });
                  window.showBubbleBar(0);
                  window._progressActive = false;
                  submitBtn.disabled = false;
                  submitBtn.textContent = 'Process My Learning Materials';
                }
              });
            }
            window.location.href = response.url;
            return;
          }
          response.json().then(function (data) {
            var msg = (data && data.error) ? data.error : 'Upload failed. Please try again.';
            window.clearBackgroundTask();
            window._mascotTalk(msg,
              { functional: true, error: true, event: 'error_message' });
            window.showBubbleBar(0);
            window._progressActive = false;
            submitBtn.disabled = false;
            submitBtn.textContent = 'Process My Learning Materials';
          }).catch(function () {
            window._mascotTalk('Upload failed. Please try again.',
              { functional: true, error: true, event: 'error_message' });
            window.showBubbleBar(0);
            window._progressActive = false;
            submitBtn.disabled = false;
            submitBtn.textContent = 'Process My Learning Materials';
          });
        })
        .catch(function () {
          window._mascotTalk('Network error. Please try again.',
            { functional: true, error: true, event: 'error_message' });
          window.showBubbleBar(0);
          window._progressActive = false;
        });

      window.startProcessProgressPoll(taskId);
    });
  };

  document.addEventListener('DOMContentLoaded', function () {
    if (document.getElementById('unified-form')) {
      window.initUploadPage();
      // Phase 0: resume the cosmetic poll if a task was in flight.
      if (window.resumeBackgroundTask) window.resumeBackgroundTask();
    }
  });
})();
