import { useQuery, useQueryClient } from '@tanstack/react-query';

type Options = Omit<RequestInit, 'body'> & { body?: unknown };
const pathFor = (path: string) =>
  path.startsWith('/api/') || path === '/api' ? path : `/api${path.startsWith('/') ? path : `/${path}`}`;

async function request(path: string, options: Options = {}) {
  const { body, ...rest } = options;
  const headers = new Headers(rest.headers);
  const multipart = body instanceof FormData;
  if (body != null && !multipart) headers.set('Content-Type', 'application/json');
  const response = await fetch(pathFor(path), {
    credentials: 'same-origin',
    ...rest,
    headers,
    body:
      body == null
        ? undefined
        : multipart || typeof body === 'string'
          ? (body as FormData | string)
          : JSON.stringify(body),
  });
  if (response.ok) return response;
  const payload = await response.json().catch(() => null);
  const detail = payload?.detail;
  const message = Array.isArray(detail)
    ? detail.map((entry: { msg: string }) => entry.msg).join(', ')
    : detail;
  if (response.status === 401 && !path.includes('/auth/') && !path.includes('/users/me'))
    window.dispatchEvent(new Event('fridgemind:unauthorized'));
  throw new Error(
    typeof message === 'string' ? message : `The request could not be completed (${response.status}).`,
  );
}

export async function api<T = any>(path: string, options?: Options): Promise<T> {
  const response = await request(path, options);
  return response.status === 204 ? (undefined as T) : response.json();
}

export async function apiBlob(path: string) {
  return (await request(path)).blob();
}

export function useData<T = any>(path: string | null, options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => api<T>(path!, { signal }),
    enabled: !!path && options?.enabled !== false,
  });
}

export function useInvalidate() {
  const client = useQueryClient();
  return () => client.invalidateQueries();
}
