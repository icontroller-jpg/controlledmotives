import { useQuery } from '@tanstack/react-query';
import { api } from '../api';

export function useNotificationCount(isLoggedIn) {
  return useQuery({
    queryKey: ['unread-count'],
    queryFn: async () => {
      const res = await api.getUnreadCount();
      return res.unread_count ?? 0;
    },
    enabled: !!isLoggedIn,
    staleTime: 30000,
    refetchInterval: 60000, // safe rate (NO 429 spam)
    refetchOnWindowFocus: false,
    // Session-expired / auth failures aren't transient — retrying won't
    // help, it just fires 3 extra requests (react-query's default) every
    // time this hook mounts. Fail once and let the count sit at its last
    // known value instead of hammering the API.
    retry: (failureCount, error) => {
      if (error?.message?.includes('Session expired')) return false;
      return failureCount < 3;
    },
  });
}