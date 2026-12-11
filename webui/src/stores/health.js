import { writable } from 'svelte/store';
import apiClient from '../api/client';
import { telemetryStream } from './telemetryStream';

function createHealthStore() {
  const { subscribe, set } = writable({
    status: 'unknown',
    services: {},
    lastUpdated: null,
  });

  let loading = false;
  let unsubscribeHealth = null;

  async function load() {
    if (loading) return;
    loading = true;
    try {
      const response = await apiClient.get('/system/health');
      set({
        status: response.data.status,
        services: response.data.results || {},
        summary: response.data.summary || { total: 0, operational: 0 },
        lastUpdated: new Date(),
      });
    } catch (error) {
      console.error('Failed to load health status:', error);
      set({
        status: 'error',
        services: {},
        summary: { total: 0, operational: 0 },
        lastUpdated: new Date(),
      });
    } finally {
      loading = false;
    }
  }

  function poll() {
    load();
    if (unsubscribeHealth) unsubscribeHealth();
    unsubscribeHealth = telemetryStream.subscribeEvent('system_health', (payload) => {
      set({
        status: payload.status || 'unknown',
        services: payload.results || {},
        summary: payload.summary || { total: 0, operational: 0 },
        lastUpdated: new Date(),
      });
    });
    return unsubscribeHealth;
  }

  function stop() {
    if (unsubscribeHealth) {
      unsubscribeHealth();
      unsubscribeHealth = null;
    }
  }

  return {
    subscribe,
    load,
    poll,
    stop,
  };
}

export const health = createHealthStore();
