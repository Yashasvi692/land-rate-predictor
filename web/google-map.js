/* Locality point overlays for the Google Maps JavaScript API. */
(() => {
  'use strict';

  const cityCenter = { lat: 17.425, lng: 78.44 };
  const money = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
  const shortMoney = new Intl.NumberFormat('en-IN', {
    notation: 'compact',
    maximumFractionDigits: 1
  });
  let pendingLoad;
  let nextCallback = 0;
  const mounts = new WeakMap();
  const authListeners = new Set();

  function loadMaps(key) {
    if (window.google?.maps?.OverlayView) return Promise.resolve(window.google.maps);
    if (pendingLoad) return pendingLoad;
    pendingLoad = new Promise((resolve, reject) => {
      const callback = '__landGoogleMapsLoaded' + (++nextCallback);
      const script = document.createElement('script');
      const url = new URL('https://maps.googleapis.com/maps/api/js');
      url.search = new URLSearchParams({
        key, callback, loading: 'async', v: 'quarterly', region: 'IN', language: 'en'
      }).toString();

      function stop(reason) {
        clearTimeout(timer);
        // A timed-out script can still finish loading and invoke its callback.
        window[callback] = () => { delete window[callback]; };
        script.remove();
        reject(new Error(reason));
      }

      const timer = setTimeout(() => stop('Google Maps took too long to load.'), 15000);
      window[callback] = () => {
        clearTimeout(timer);
        delete window[callback];
        if (window.google?.maps?.OverlayView) resolve(window.google.maps);
        else reject(new Error('The Google Maps library could not start.'));
      };
      script.async = true;
      script.src = url.href;
      script.onerror = () => stop('Google Maps could not connect.');
      document.head.append(script);
    }).finally(() => { pendingLoad = undefined; });
    return pendingLoad;
  }

  function markerStyles() {
    if (document.getElementById('land-google-marker-styles')) return;
    const style = document.createElement('style');
    style.id = 'land-google-marker-styles';
    style.textContent = `
      .land-google-marker {
        position:absolute; display:grid; place-items:center; transform:translate(-50%,-50%);
        width:28px; height:28px; border:0; padding:0; appearance:none;
        background:transparent; cursor:pointer; color:#10372d; font:600 12px/1.25 system-ui,sans-serif;
      }
      .land-google-marker::before {
        content:""; display:block; border-radius:50%; width:12px; height:12px;
        background:#267b61; border:2px solid white; box-shadow:0 1px 4px #183a375e;
      }
      .land-google-marker span {
        position:absolute; bottom:23px; left:50%; transform:translateX(-50%); display:none;
        width:max-content; max-width:175px; padding:4px 8px; border-radius:6px;
        background:#fff; border:1px solid #cbded6; box-shadow:0 1px 5px #183a373b;
        white-space:normal; text-align:center;
      }
      .land-google-marker[data-labeled="true"] span,
      .land-google-marker:hover span, .land-google-marker:focus-visible span,
      .land-google-marker[data-active="true"] span { display:block; }
      .land-google-marker:hover, .land-google-marker:focus-visible,
      .land-google-marker[data-active="true"] { z-index:2; }
      .land-google-marker[data-active="true"] span { background:#134f40; color:white; border-color:white; }
      .land-google-marker[data-active="true"]::before { width:16px; height:16px; background:#134f40; }
      .land-google-marker:focus-visible { outline:2px solid #134f40; outline-offset:1px; border-radius:50%; }
    `;
    document.head.append(style);
  }

  function makeMap(maps, element, localities, events) {
    markerStyles();
    const map = new maps.Map(element, {
      center: cityCenter, zoom: 11, minZoom: 5, maxZoom: 20,
      mapTypeId: 'roadmap', disableDefaultUI: true, clickableIcons: false,
      gestureHandling: 'greedy', streetViewControl: false
    });
    const points = new Map();
    const bounds = new maps.LatLngBounds();

    class LocalityPoint extends maps.OverlayView {
      constructor(locality) {
        super();
        this.position = new maps.LatLng(locality.lat, locality.lng);
        this.button = document.createElement('button');
        this.button.type = 'button';
        this.button.className = 'land-google-marker';
        const label = document.createElement('span');
        const rate = locality.observations?.at(-1)?.rate;
        const hasRate = Number.isFinite(rate);
        label.textContent = hasRate ? locality.name + ' · Auction ₹' + shortMoney.format(rate) : locality.name;
        const description = hasRate ? locality.name + ', historical auction average ₹' + money.format(rate) + ' per square yard' : locality.name;
        this.button.setAttribute('aria-label', description);
        this.button.title = description;
        this.button.append(label);
        this.button.addEventListener('mouseenter', () => events.onPreview?.(locality.id));
        this.button.addEventListener('mouseleave', () => events.onPreview?.(null));
        this.button.addEventListener('focus', () => events.onPreview?.(locality.id));
        this.button.addEventListener('blur', () => events.onPreview?.(null));
        this.button.addEventListener('click', () => events.onSelect?.(locality.id));
        maps.OverlayView.preventMapHitsAndGesturesFrom(this.button);
      }

      onAdd() { this.getPanes().overlayMouseTarget.append(this.button); }

      draw() {
        const pixel = this.getProjection().fromLatLngToDivPixel(this.position);
        if (!pixel) return;
        this.button.style.left = pixel.x + 'px';
        this.button.style.top = pixel.y + 'px';
        this.button.dataset.labeled = String(map.getZoom() >= 12);
      }

      onRemove() { this.button.remove(); }
    }

    for (const locality of localities) {
      if (!Number.isFinite(locality.lat) || !Number.isFinite(locality.lng)) continue;
      if (points.has(locality.id)) continue;
      const point = new LocalityPoint(locality);
      points.set(locality.id, point);
      bounds.extend(point.position);
      point.setMap(map);
    }

    const outside = map.addListener('click', event => events.onOutside?.(event.latLng?.toJSON()));
    function reset() {
      if (points.size > 1) map.fitBounds(bounds, 48);
      else {
        map.setCenter(points.values().next().value?.position ?? cityCenter);
        map.setZoom(11);
      }
    }
    reset();
    return {
      map,
      controller: {
        setActive(id) {
          for (const [key, point] of points) point.button.dataset.active = String(key === id);
        },
        focus(id) {
          const point = points.get(id);
          if (!point) return;
          map.panTo(point.position);
          map.setZoom(Math.max(13, map.getZoom() ?? 11));
        },
        reset,
        zoom(delta) {
          if (Number.isFinite(delta)) {
            map.setZoom(Math.max(5, Math.min(20, (map.getZoom() ?? 11) + delta)));
          }
        }
      },
      remove() {
        outside.remove();
        for (const point of points.values()) point.setMap(null);
        maps.event.clearInstanceListeners(map);
        element.replaceChildren();
      }
    };
  }

  window.startLandGoogleMap = function (options) {
    const { element, localities, key, onReady, onFailure } = options;
    mounts.get(element)?.();
    if (!String(key ?? '').trim()) {
      onFailure?.('A Google Maps browser key is required.');
      return;
    }
    let stopped = false;
    let instance;
    let tiles;
    let timer;
    function destroy() {
      if (stopped) return;
      stopped = true;
      clearTimeout(timer);
      authListeners.delete(fail);
      tiles?.remove();
      instance?.remove();
      mounts.delete(element);
    }
    function fail(reason) {
      if (stopped) return;
      destroy();
      onFailure?.(reason);
    }
    // Google's authentication callback can run after the map has first rendered.
    if (!authListeners.size) {
      const previous = window.gm_authFailure;
      if (!previous?.landMapHandler) {
        const handleAuth = () => {
          for (const listener of Array.from(authListeners)) {
            listener('Google Maps could not authorize this key for this site.');
          }
          previous?.();
        };
        handleAuth.landMapHandler = true;
        window.gm_authFailure = handleAuth;
      }
    }
    authListeners.add(fail);
    mounts.set(element, destroy);
    loadMaps(key.trim()).then(maps => {
      if (stopped) return;
      instance = makeMap(maps, element, localities, options);
      timer = setTimeout(() => fail('Google Maps tiles took too long to load.'), 15000);
      tiles = maps.event.addListenerOnce(instance.map, 'tilesloaded', () => {
        clearTimeout(timer);
        if (!stopped) onReady?.({ ...instance.controller, destroy });
      });
    }).catch(error => fail(error.message));
    return destroy;
  };
})();
