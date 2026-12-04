/*
 * MediFind app shell script (loaded on every page).
 *  - Item 9: register the service worker (weak internet support).
 *  - Item 10: "A+" bigger text button.
 */
(function () {
  'use strict';

  // Item 9: register the service worker. Errors are ignored quietly:
  // the site works the same without it.
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {
        console.info('MediFind: offline support is not available in this browser.');
      });
    });
  }

  // Item 10: bigger text. The saved choice is applied early by a tiny script in <head>.
  var TEXT_SIZE_KEY = 'medifind-text-size';

  function updateTextSizeButtons(isLarge) {
    var buttons = document.querySelectorAll('.js-text-size-toggle');
    buttons.forEach(function (button) {
      button.setAttribute('aria-pressed', isLarge ? 'true' : 'false');
      button.setAttribute('aria-label', isLarge ? 'Normal text' : 'Larger text');
      button.setAttribute('title', isLarge ? 'Normal text' : 'Larger text');
      button.querySelector('.text-size-label').textContent = isLarge ? 'A−' : 'A+';
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var root = document.documentElement;
    updateTextSizeButtons(root.classList.contains('large-text'));

    document.querySelectorAll('.js-text-size-toggle').forEach(function (button) {
      button.addEventListener('click', function () {
        var isLarge = root.classList.toggle('large-text');
        try {
          localStorage.setItem(TEXT_SIZE_KEY, isLarge ? 'large' : 'normal');
        } catch (e) {
          // Private mode or storage blocked: the choice just is not remembered.
        }
        updateTextSizeButtons(isLarge);
      });
    });
  });
})();
