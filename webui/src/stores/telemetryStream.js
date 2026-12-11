import { writable } from 'svelte/store';
import { API_BASE_URL } from '../api/client';

function createTelemetryStream() {
  const { subscribe, set } = writable({
    connected: false,
    lastPluginEvent: null,
    errorCount: 0,
  });

  let eventSource = null;
  let reconnectTimer = null;
  let reconnectDelay = 2000;
  let refCount = 0;

  /** @type {Map<string, Set<(payload: any, rawEvent: MessageEvent) => void>>} */
  const listeners = new Map();
  /** @type {Set<() => void>} */
  const errorHandlers = new Set();
  /** @type {Set<() => void>} */
  const connectHandlers = new Set();

  function attachEventListener(eventName) {
    if (!eventSource) return;
    eventSource.addEventListener(eventName, (event) => {
      reconnectDelay = 2000;
      let payload;
      try {
        payload = JSON.parse(event.data);
      } catch (err) {
        console.error(`Failed to parse telemetry SSE event '${eventName}':`, err);
        return;
      }

      if (eventName === 'plugin_telemetry') {
        set({
          connected: true,
          lastPluginEvent: { ...payload, receivedAt: Date.now() },
          errorCount: 0,
        });
      }

      const handlers = listeners.get(eventName);
      if (handlers) {
        handlers.forEach((fn) => {
          try {
            fn(payload, event);
          } catch (err) {
            console.error(`Telemetry listener error for '${eventName}':`, err);
          }
        });
      }
    });
  }

  function open() {
    if (eventSource) return;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }

    const streamUrl = `${API_BASE_URL}/system/telemetry/stream`;
    try {
      eventSource = new EventSource(streamUrl, { withCredentials: true });

      eventSource.onopen = () => {
        reconnectDelay = 2000;
        set({ connected: true, lastPluginEvent: null, errorCount: 0 });
        connectHandlers.forEach((fn) => {
          try {
            fn();
          } catch (err) {
            console.error('Telemetry connect handler error:', err);
          }
        });
      };

      for (const eventName of listeners.keys()) {
        attachEventListener(eventName);
      }
      if (!listeners.has('plugin_telemetry')) {
        attachEventListener('plugin_telemetry');
      }

      eventSource.onerror = () => {
        errorHandlers.forEach((fn) => {
          try {
            fn();
          } catch (err) {
            console.error('Telemetry error handler error:', err);
          }
        });

        if (eventSource) {
          eventSource.close();
          eventSource = null;
        }
        if (refCount > 0 && !reconnectTimer) {
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            reconnectDelay = Math.min(reconnectDelay * 1.5, 30000);
            if (refCount > 0) open();
          }, reconnectDelay);
        }
      };
    } catch (err) {
      console.error('Failed to establish unified telemetry EventSource:', err);
    }
  }

  function closeIfIdle() {
    if (refCount > 0) return;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (eventSource) {
      eventSource.close();
      eventSource = null;
    }
    set({ connected: false, lastPluginEvent: null, errorCount: 0 });
  }

  function subscribeEvent(eventName, handler) {
    let setForEvent = listeners.get(eventName);
    const isNewEventType = !setForEvent;
    if (!setForEvent) {
      setForEvent = new Set();
      listeners.set(eventName, setForEvent);
    }
    setForEvent.add(handler);
    refCount += 1;

    if (!eventSource) {
      open();
    } else if (isNewEventType) {
      attachEventListener(eventName);
    }

    return () => {
      const current = listeners.get(eventName);
      if (current && current.delete(handler)) {
        refCount = Math.max(0, refCount - 1);
        if (current.size === 0) {
          listeners.delete(eventName);
        }
      }
      closeIfIdle();
    };
  }

  function onError(handler) {
    errorHandlers.add(handler);
    return () => errorHandlers.delete(handler);
  }

  function onConnect(handler) {
    connectHandlers.add(handler);
    return () => connectHandlers.delete(handler);
  }

  return {
    subscribe,
    subscribeEvent,
    onError,
    onConnect,
  };
}

export const telemetryStream = createTelemetryStream();
