/**
 * Kia Admin - Main Application JavaScript
 */

// ===== Constants =====
const APP_CONFIG = {
  apiBaseUrl: '/api/v1',
  storageKeys: {
    theme: 'kia-admin-theme',
    sidebarCollapsed: 'kia-admin-sidebar-collapsed',
    user: 'kia-admin-user'
  }
};

// ===== State Management =====
const AppState = {
  user: null,
  theme: 'light',
  sidebarCollapsed: false,

  init() {
    this.theme = localStorage.getItem(APP_CONFIG.storageKeys.theme) || 'light';
    this.sidebarCollapsed = localStorage.getItem(APP_CONFIG.storageKeys.sidebarCollapsed) === 'true';
    this.user = JSON.parse(localStorage.getItem(APP_CONFIG.storageKeys.user) || 'null');
  },

  setTheme(theme) {
    this.theme = theme;
    localStorage.setItem(APP_CONFIG.storageKeys.theme, theme);
    document.documentElement.setAttribute('data-theme', theme);
  },

  toggleSidebar() {
    this.sidebarCollapsed = !this.sidebarCollapsed;
    localStorage.setItem(APP_CONFIG.storageKeys.sidebarCollapsed, this.sidebarCollapsed);
    return this.sidebarCollapsed;
  },

  setUser(user) {
    this.user = user;
    if (user) {
      localStorage.setItem(APP_CONFIG.storageKeys.user, JSON.stringify(user));
    } else {
      localStorage.removeItem(APP_CONFIG.storageKeys.user);
    }
  }
};

// ===== UI Components =====
const UI = {
  // Sidebar Toggle
  initSidebar() {
    const sidebar = document.querySelector('.sidebar');
    const toggleBtn = document.querySelector('.sidebar-toggle');

    if (sidebar && AppState.sidebarCollapsed) {
      sidebar.classList.add('collapsed');
    }

    if (toggleBtn) {
      toggleBtn.addEventListener('click', () => {
        const collapsed = AppState.toggleSidebar();
        sidebar?.classList.toggle('collapsed', collapsed);
      });
    }
  },

  // Dropdown
  initDropdowns() {
    document.querySelectorAll('.dropdown').forEach(dropdown => {
      const trigger = dropdown.querySelector('.dropdown-trigger');
      trigger?.addEventListener('click', (e) => {
        e.stopPropagation();
        dropdown.classList.toggle('open');
      });
    });

    document.addEventListener('click', () => {
      document.querySelectorAll('.dropdown.open').forEach(d => d.classList.remove('open'));
    });
  },

  // Modal
  openModal(modalId) {
    const modal = document.getElementById(modalId);
    const backdrop = document.querySelector('.modal-backdrop');
    if (modal) {
      modal.classList.add('open');
      backdrop?.classList.add('open');
      document.body.style.overflow = 'hidden';
    }
  },

  closeModal(modalId) {
    const modal = document.getElementById(modalId);
    const backdrop = document.querySelector('.modal-backdrop');
    if (modal) {
      modal.classList.remove('open');
      backdrop?.classList.remove('open');
      document.body.style.overflow = '';
    }
  },

  initModals() {
    document.querySelectorAll('[data-modal-open]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.openModal(btn.dataset.modalOpen);
      });
    });

    document.querySelectorAll('[data-modal-close]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.closeModal(btn.dataset.modalClose);
      });
    });

    document.querySelector('.modal-backdrop')?.addEventListener('click', () => {
      document.querySelectorAll('.modal.open').forEach(m => {
        this.closeModal(m.id);
      });
    });
  },

  // Tabs
  initTabs() {
    document.querySelectorAll('.tabs').forEach(tabContainer => {
      const tabs = tabContainer.querySelectorAll('.tab');
      const panels = document.querySelectorAll(`[data-tab-panel]`);

      tabs.forEach(tab => {
        tab.addEventListener('click', () => {
          const target = tab.dataset.tab;

          tabs.forEach(t => t.classList.remove('active'));
          tab.classList.add('active');

          panels.forEach(panel => {
            panel.hidden = panel.dataset.tabPanel !== target;
          });
        });
      });
    });
  },

  // Toast Notifications
  toast(message, type = 'info', duration = 3000) {
    const container = document.getElementById('toast-container') || this.createToastContainer();
    const toast = document.createElement('div');
    toast.className = `alert alert-${type}`;
    toast.innerHTML = `
      <span>${message}</span>
      <button class="btn-ghost btn-icon btn-sm" onclick="this.parentElement.remove()">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <line x1="18" y1="6" x2="6" y2="18"></line>
          <line x1="6" y1="6" x2="18" y2="18"></line>
        </svg>
      </button>
    `;
    container.appendChild(toast);

    setTimeout(() => toast.remove(), duration);
  },

  createToastContainer() {
    const container = document.createElement('div');
    container.id = 'toast-container';
    container.style.cssText = `
      position: fixed;
      top: 80px;
      right: 24px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      z-index: 700;
      max-width: 400px;
    `;
    document.body.appendChild(container);
    return container;
  }
};

// ===== Form Utilities =====
const Forms = {
  serialize(form) {
    const formData = new FormData(form);
    const data = {};
    formData.forEach((value, key) => {
      if (data[key]) {
        if (!Array.isArray(data[key])) {
          data[key] = [data[key]];
        }
        data[key].push(value);
      } else {
        data[key] = value;
      }
    });
    return data;
  },

  validate(form) {
    const inputs = form.querySelectorAll('[required]');
    let isValid = true;

    inputs.forEach(input => {
      const value = input.value.trim();
      const formGroup = input.closest('.form-group');

      if (!value) {
        isValid = false;
        input.classList.add('error');
        if (formGroup) {
          formGroup.querySelector('.form-error')?.remove();
          const error = document.createElement('div');
          error.className = 'form-error';
          error.textContent = '필수 입력 항목입니다';
          formGroup.appendChild(error);
        }
      } else {
        input.classList.remove('error');
        formGroup?.querySelector('.form-error')?.remove();
      }
    });

    return isValid;
  },

  reset(form) {
    form.reset();
    form.querySelectorAll('.error').forEach(el => el.classList.remove('error'));
    form.querySelectorAll('.form-error').forEach(el => el.remove());
  }
};

// ===== API Client =====
const API = {
  async request(endpoint, options = {}) {
    const url = `${APP_CONFIG.apiBaseUrl}${endpoint}`;
    const headers = {
      'Content-Type': 'application/json',
      ...options.headers
    };

    // Add auth token if available
    const user = AppState.user;
    if (user?.token) {
      headers['Authorization'] = `Bearer ${user.token}`;
    }

    try {
      const response = await fetch(url, {
        ...options,
        headers
      });

      if (!response.ok) {
        throw new Error(`API Error: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Request failed:', error);
      throw error;
    }
  },

  get(endpoint) {
    return this.request(endpoint, { method: 'GET' });
  },

  post(endpoint, data) {
    return this.request(endpoint, {
      method: 'POST',
      body: JSON.stringify(data)
    });
  },

  put(endpoint, data) {
    return this.request(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data)
    });
  },

  delete(endpoint) {
    return this.request(endpoint, { method: 'DELETE' });
  }
};

// ===== Auth Module =====
const Auth = {
  isAuthenticated() {
    return !!AppState.user;
  },

  async login(email, password) {
    // Mock login for demo
    if (email && password) {
      const user = {
        id: 1,
        email: email,
        name: email.split('@')[0],
        role: 'admin',
        token: 'mock-jwt-token'
      };
      AppState.setUser(user);
      return user;
    }
    throw new Error('Invalid credentials');
  },

  logout() {
    AppState.setUser(null);
    window.location.href = 'login.html';
  },

  requireAuth() {
    if (!this.isAuthenticated() && !window.location.pathname.includes('login')) {
      window.location.href = 'login.html';
    }
  }
};

// ===== Utilities =====
const Utils = {
  formatNumber(num) {
    return new Intl.NumberFormat('ko-KR').format(num);
  },

  formatDate(date, format = 'YYYY-MM-DD') {
    const d = new Date(date);
    const year = d.getFullYear();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    const hours = String(d.getHours()).padStart(2, '0');
    const minutes = String(d.getMinutes()).padStart(2, '0');

    return format
      .replace('YYYY', year)
      .replace('MM', month)
      .replace('DD', day)
      .replace('HH', hours)
      .replace('mm', minutes);
  },

  formatBytes(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  },

  debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
      const later = () => {
        clearTimeout(timeout);
        func(...args);
      };
      clearTimeout(timeout);
      timeout = setTimeout(later, wait);
    };
  },

  truncate(str, length = 50) {
    if (str.length <= length) return str;
    return str.substring(0, length) + '...';
  }
};

// ===== Page-specific Initializers =====
const Pages = {
  // Dashboard
  initDashboard() {
    // Stats would be loaded from API
    console.log('Dashboard initialized');
  },

  // Data List
  initDataList() {
    const searchInput = document.querySelector('.header-search input');
    if (searchInput) {
      searchInput.addEventListener('input', Utils.debounce((e) => {
        console.log('Searching:', e.target.value);
      }, 300));
    }
  },

  // Upload
  initUpload() {
    const dropzone = document.querySelector('.dropzone');
    if (dropzone) {
      ['dragenter', 'dragover'].forEach(event => {
        dropzone.addEventListener(event, (e) => {
          e.preventDefault();
          dropzone.classList.add('dragover');
        });
      });

      ['dragleave', 'drop'].forEach(event => {
        dropzone.addEventListener(event, (e) => {
          e.preventDefault();
          dropzone.classList.remove('dragover');
        });
      });

      dropzone.addEventListener('drop', (e) => {
        const files = e.dataTransfer.files;
        this.handleFileUpload(files);
      });
    }
  },

  handleFileUpload(files) {
    console.log('Files to upload:', files);
    UI.toast(`${files.length}개 파일 업로드 시작`, 'info');
  }
};

// ===== Application Initialization =====
document.addEventListener('DOMContentLoaded', () => {
  // Initialize state
  AppState.init();

  // Apply theme
  document.documentElement.setAttribute('data-theme', AppState.theme);

  // Initialize UI components
  UI.initSidebar();
  UI.initDropdowns();
  UI.initModals();
  UI.initTabs();

  // Check auth (skip for login page)
  if (!window.location.pathname.includes('login')) {
    Auth.requireAuth();
  }

  // Page-specific initialization
  const page = document.body.dataset.page;
  if (page && Pages[`init${page}`]) {
    Pages[`init${page}`]();
  }
});

// ===== Export for global use =====
window.KiaAdmin = {
  UI,
  Forms,
  API,
  Auth,
  Utils,
  AppState
};
