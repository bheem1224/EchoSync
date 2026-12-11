import { writable } from 'svelte/store';
import apiClient from '../api/client';
import { telemetryStream } from './telemetryStream';

function createSystemStatusStore() {
  const { subscribe, set, update } = writable({
    status: 'online',
    restart_pending: false,
    platform: null,
    python_version: null,
    lastUpdated: null,
  });

  let unsubscribeHealth = null;
  let unsubscribeError = null;
  // Require 4 consecutive failures before showing the offline banner.
  let consecutiveFailures = 0;
  const FAILURES_BEFORE_OFFLINE = 4;

  async function load() {
    try {
      const response = await apiClient.get('/system/health');
      consecutiveFailures = 0;
      set({
        ...response.data,
        lastUpdated: new Date(),
      });
    } catch {
      consecutiveFailures += 1;
      if (consecutiveFailures >= FAILURES_BEFORE_OFFLINE) {
        update(state => ({ ...state, status: 'offline' }));
      }
      // Below threshold: stay silent — don't set offline yet
    }
  }

  function startPolling() {
    if (unsubscribeHealth) return;
    // Initial fetch for instantaneous render
    load();

    unsubscribeHealth = telemetryStream.subscribeEvent('system_health', (data) => {
      consecutiveFailures = 0;
      const system = data.system || {};
      set({
        status: system.status || data.status || 'online',
        restart_pending: Boolean(system.restart_pending),
        platform: system.platform || null,
        python_version: system.python_version || null,
        uptime: system.uptime,
        lastUpdated: new Date(),
      });
    });

    unsubscribeError = telemetryStream.onError(() => {
      consecutiveFailures += 1;
      if (consecutiveFailures >= FAILURES_BEFORE_OFFLINE) {
        update(state => ({ ...state, status: 'offline' }));
      }
    });
  }

  function stopPolling() {
    if (unsubscribeHealth) {
      unsubscribeHealth();
      unsubscribeHealth = null;
    }
    if (unsubscribeError) {
      unsubscribeError();
      unsubscribeError = null;
    }
    consecutiveFailures = 0;
  }

  return {
    subscribe,
    load,
    startPolling,
    stopPolling,
  };
}

export const systemStatus = createSystemStatusStore();
