/**
 * app.js — Shared JavaScript for Medical Camp App
 * Toast manager, skeleton loaders, sidebar toggle, mobile UX
 */

'use strict';

// ── Toast Manager ─────────────────────────────────────────────────────
const TOAST_ICONS = {
  success: 'bi-check-circle-fill',
  error: 'bi-x-circle-fill',
  danger: 'bi-x-circle-fill',
  warning: 'bi-exclamation-triangle-fill',
  info: 'bi-info-circle-fill',
};
const TOAST_COLORS = {
  success: '#16a34a',
  error: '#dc2626',
  danger: '#dc2626',
  warning: '#d97706',
  info: '#2563eb',
};

function showToast(message, type = 'info', duration = 3500) {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = `toast-item toast-${type}`;
  toast.setAttribute('role', 'alert');
  toast.setAttribute('aria-live', 'polite');

  const icon = TOAST_ICONS[type] || TOAST_ICONS.info;
  const color = TOAST_COLORS[type] || TOAST_COLORS.info;

  toast.innerHTML = `
    <i class="bi ${icon}" style="color:${color};font-size:1.1rem;flex-shrink:0"></i>
    <span style="flex:1">${message}</span>
    <button onclick="dismissToast(this.parentElement)" 
            style="background:none;border:none;cursor:pointer;padding:0 0 0 0.5rem;color:#64748b;font-size:1rem"
            aria-label="Dismiss notification">
      <i class="bi bi-x-lg"></i>
    </button>
  `;

  container.appendChild(toast);

  // Auto dismiss
  const timer = setTimeout(() => dismissToast(toast), duration);
  toast._timer = timer;
}

function dismissToast(toast) {
  if (!toast || !toast.parentElement) return;
  clearTimeout(toast._timer);
  toast.classList.add('toast-dismiss');
  setTimeout(() => toast.remove(), 250);
}

window.showToast = showToast;
window.dismissToast = dismissToast;


// ── Sidebar mobile toggle ─────────────────────────────────────────────
const sidebarToggle = document.getElementById('sidebar-toggle');
const appSidebar = document.getElementById('app-sidebar');

if (sidebarToggle && appSidebar) {
  // Create overlay
  const overlay = document.createElement('div');
  overlay.style.cssText = `
    display:none;position:fixed;inset:0;background:rgba(0,0,0,0.4);
    z-index:850;backdrop-filter:blur(2px);transition:opacity 0.2s;
  `;
  overlay.setAttribute('aria-hidden', 'true');
  document.body.appendChild(overlay);

  sidebarToggle.addEventListener('click', () => {
    const isOpen = appSidebar.classList.contains('mobile-open');
    if (isOpen) {
      appSidebar.classList.remove('mobile-open');
      overlay.style.display = 'none';
      document.body.style.overflow = '';
    } else {
      appSidebar.classList.add('mobile-open');
      overlay.style.display = 'block';
      document.body.style.overflow = 'hidden';
    }
  });

  overlay.addEventListener('click', () => {
    appSidebar.classList.remove('mobile-open');
    overlay.style.display = 'none';
    document.body.style.overflow = '';
  });
}


// ── Form loading state ────────────────────────────────────────────────
document.querySelectorAll('form').forEach(form => {
  form.addEventListener('submit', () => {
    // Prevent double submit
    const submitBtn = form.querySelector('[type="submit"]:not([data-no-loading])');
    if (submitBtn && !form.classList.contains('was-validated')) return;
    if (submitBtn) {
      const spinner = submitBtn.querySelector('.spinner-border');
      if (spinner) spinner.classList.remove('d-none');
      submitBtn.disabled = true;
    }
  });
});


// ── Skeleton loader trigger ───────────────────────────────────────────
function showSkeleton(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = Array(3).fill(`
    <div class="mb-3">
      <div class="skeleton skeleton-line mb-2"></div>
      <div class="skeleton skeleton-line mb-2" style="width:70%"></div>
      <div class="skeleton skeleton-block" style="height:60px"></div>
    </div>
  `).join('');
}
window.showSkeleton = showSkeleton;


// ── Automatically dismiss Bootstrap alerts after 5s ───────────────────
document.querySelectorAll('.alert.alert-dismissible').forEach(alert => {
  setTimeout(() => {
    const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
    if (bsAlert) bsAlert.close();
  }, 5000);
});


// ── Service worker registration ───────────────────────────────────────
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/static/js/sw.js', { scope: '/' })
      .then(reg => console.log('[SW] Registered:', reg.scope))
      .catch(err => console.warn('[SW] Registration failed:', err));
  });
}


// ── PWA install prompt ────────────────────────────────────────────────
let deferredPrompt;
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
  // Could show a custom install button here
});


// ── Keyboard shortcuts ────────────────────────────────────────────────
document.addEventListener('keydown', (e) => {
  // Alt+H → Home
  if (e.altKey && e.key === 'h') {
    window.location.href = '/dashboard';
  }
});


// ── fromjson filter polyfill (for Jinja2 compatibility) ───────────────
// Jinja2 doesn't have a built-in fromjson filter — we handle it in the template
// by parsing JSON strings passed from Flask as data attributes.


// ── Confirm dialogs with accessibility ───────────────────────────────
document.querySelectorAll('[data-confirm]').forEach(el => {
  el.addEventListener('click', (e) => {
    const msg = el.getAttribute('data-confirm');
    if (!confirm(msg)) e.preventDefault();
  });
});


// ── Auto-focus first form field ───────────────────────────────────────
(function() {
  const firstInput = document.querySelector('input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"])');
  if (firstInput && !firstInput.closest('.modal')) {
    // Small delay to avoid scroll jump
    setTimeout(() => firstInput.focus({ preventScroll: true }), 100);
  }
})();
