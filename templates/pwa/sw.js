// Item 9: MediFind service worker (weak internet).
// Rules, kept simple and safe:
//  - HTML pages: network only. If the network fails, show the saved offline page.
//    HTML pages are NEVER cached (they hold private data and stock that must not go stale).
//  - Same-origin GET /static/ files: cache first (CSS, JS, icons load fast on slow internet).
//  - Everything else (POST, other sites, /admin/): not touched, the browser handles it.
var CACHE_NAME = '{{ cache_name }}';
var OFFLINE_URL = '{{ offline_url }}';
var STATIC_PREFIX = '{{ static_prefix }}';
var PRECACHE_URLS = [
  OFFLINE_URL,{% for url in precache_urls %}
  '{{ url }}',{% endfor %}
];

// Install: save the offline page and the core static files.
self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.addAll(PRECACHE_URLS);
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

// Activate: delete caches from older versions.
self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      return Promise.all(names.filter(function (name) {
        return name.indexOf('medifind-') === 0 && name !== CACHE_NAME;
      }).map(function (name) {
        return caches.delete(name);
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (request.method !== 'GET') {
    return;  // POST etc.: never touched, never cached
  }
  var url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;  // CDN files (Bootstrap, Leaflet, map tiles): browser handles them
  }

  if (request.mode === 'navigate') {
    // NAVIGATION_NETWORK_ONLY: pages come from the network; nothing is stored.
    event.respondWith(
      fetch(request).catch(function () {
        return caches.match(OFFLINE_URL);
      })
    );
    return;
  }

  if (url.pathname.indexOf(STATIC_PREFIX) === 0) {
    // STATIC_CACHE_FIRST: use the saved copy, else download and save it.
    event.respondWith(
      caches.match(request).then(function (cached) {
        if (cached) {
          return cached;
        }
        return fetch(request).then(function (response) {
          if (response.ok) {
            var copy = response.clone();
            caches.open(CACHE_NAME).then(function (cache) {
              cache.put(request, copy);
            });
          }
          return response;
        });
      })
    );
  }
});
