import { writable } from 'svelte/store';
import apiClient from '../api/client';
import { telemetryStream } from './telemetryStream';

const initialQueueState = {
  running_jobs: [],
  pending_jobs: [],
  blocked_jobs: [],
  stats: {
    total: 0,
    running: 0,
    pending: 0,
    blocked: 0
  },
  cancellingJobs: new Set()
};

function createTaskManagerStore() {
  const { subscribe, set, update } = writable(initialQueueState);
  let unsubscribeQueue = null;

  function connect() {
    disconnect();

    unsubscribeQueue = telemetryStream.subscribeEvent('task_queue_update', (payload) => {
      update((state) => ({
        ...state,
        running_jobs: payload.running_jobs || [],
        pending_jobs: payload.pending_jobs || [],
        blocked_jobs: payload.blocked_jobs || [],
        stats: payload.stats || { total: 0, running: 0, pending: 0, blocked: 0 }
      }));
    });
  }

  function disconnect() {
    if (unsubscribeQueue) {
      unsubscribeQueue();
      unsubscribeQueue = null;
    }
  }

  async function cancelJob(jobName) {
    update((state) => {
      const cancelling = new Set(state.cancellingJobs);
      cancelling.add(jobName);
      return { ...state, cancellingJobs: cancelling };
    });

    try {
      const response = await apiClient.post(`/system/jobs/${jobName}/cancel`);

      if (response.status !== 200) {
        throw new Error(`Failed to cancel job: ${(response.statusText || 'Error')}`);
      }
    } catch (err) {
      console.error(`Error cancelling job ${jobName}:`, err);
    } finally {
      setTimeout(() => {
        update((state) => {
          const cancelling = new Set(state.cancellingJobs);
          cancelling.delete(jobName);
          return { ...state, cancellingJobs: cancelling };
        });
      }, 1500);
    }
  }

  return {
    subscribe,
    connect,
    disconnect,
    cancelJob,
    reset: () => set(initialQueueState)
  };
}

export const taskManager = createTaskManagerStore();
