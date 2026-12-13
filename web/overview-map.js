/* Offline geographic overview. Street blocks and road alignments are schematic. */
(() => {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const origin = {lng: 78.05, lat: 17.66};
  const scalePerDegree = {lng: 2600, lat: 2700};
  const project = (lng, lat) => ({ x: (lng - origin.lng) * scalePerDegree.lng, y: (origin.lat - lat) * scalePerDegree.lat });

  function node(tag, attributes = {}, parent) {
    const result = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attributes)) result.setAttribute(key, value);
    if (parent) parent.appendChild(result);
    return result;
  }

  function random(x, y, seed) {
    const value = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453;
    return value - Math.floor(value);
  }

  // A continuous, gently warped street lattice makes adjoining blocks meet at shared corners.
  function vertex(col, row) {
    const x = col * 30 + row * 3;
    const y = row * 24 - col * 2;
    return [
      x + 22 * Math.sin(y / 95) + 13 * Math.sin((x + y) / 114) + random(col, row, 1) * 8,
      y + 15 * Math.sin(x / 137) - 11 * Math.cos((x - y) / 86) + random(col, row, 2) * 7
    ];
  }

  function cityBlocks(group) {
    const tones = ['#e4e5da', '#e0e2d6', '#e9e9de', '#dce0d2', '#e8e8df', '#dce2d1', '#e7e6db'];
    const aggregates = tones.map(() => []);
    const details = [];
    const lanes = [];
    const gardens = [];
    const compactPoint = pair => pair.map(n => Math.round(n)).join(',');
    for (let row = -18; row < 76; row++) {
      for (let col = -29; col < 88; col++) {
        const corners = [vertex(col, row), vertex(col + 1, row), vertex(col + 1, row + 1), vertex(col, row + 1)];
        const [x, y] = corners[0];
        if (x < -500 || x > 2300 || y < -300 || y > 1550) continue;
        const v = random(col, row, 4);
        const center = corners.reduce((acc, p) => [acc[0] + p[0] / 4, acc[1] + p[1] / 4], [0, 0]);
        const urban = Math.hypot((x - 1050) / 650, (y - 610) / 440) < 1 + Math.sin(y / 80) * .19;
        const inset = urban ? .045 : .065;
        const points = corners.map(p => [p[0] + (center[0] - p[0]) * inset, p[1] + (center[1] - p[1]) * inset]);
        const outline = 'M' + points.map(compactPoint).join('L') + 'Z';
        const green = .46 * Math.sin(x / 83) + .4 * Math.cos(y / 65) + .18 * Math.sin((x + y) / 29);
        if (!urban && green + v * .55 > .6) gardens.push(outline);
        else aggregates[Math.floor(v * tones.length)].push(outline);
        if (urban && v > .35) {
          const [a, b, c, d] = points;
          const pointOn = (p, q, t) => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t];
          const top = pointOn(a, b, .32 + v * .35);
          const bottom = pointOn(d, c, .32 + v * .35);
          lanes.push('M' + compactPoint(top) + 'L' + compactPoint(bottom));
          if (v > .58) details.push('M' + compactPoint(pointOn(a, d, .52)) + 'L' + compactPoint(pointOn(top, bottom, .54)));
        }
      }
    }
    aggregates.forEach((paths, i) => node('path', { d: paths.join(''), fill: tones[i] }, group));
    node('path', { d: gardens.join(''), fill: '#d5dfca' }, group);
    node('path', { d: lanes.join(''), fill: 'none', stroke: '#f4f2e9', 'stroke-width': 1.65 }, group);
    node('path', { d: details.join(''), fill: 'none', stroke: '#f3f0e7', 'stroke-width': 1.25 }, group);
  }

  const reserves = [
    'M23 320Q60 292 99 283L128 245 180 242 214 214 256 208 273 230 304 241 321 267 285 279 274 300 244 304 211 330 158 336 132 363 97 370 60 386 16 371Z',
    'M511 533L547 504 578 515 602 508 629 525 615 546 589 553 584 578 555 603 534 600 521 578 495 558Z',
    'M772 488L798 479 812 493 827 489 850 512 841 535 803 553 771 542 758 520Z',
    'M889 629L903 616 922 622 935 638 928 659 909 664 895 655 885 646Z',
    'M974 618L992 619 994 633 1004 639 1003 657 974 664 964 649Z',
    'M1266 510L1303 490 1331 508 1344 545 1337 558 1343 577 1311 588 1289 579 1283 554 1267 541Z',
    'M906 796L938 772 960 778 971 804 986 811 990 835 964 847 944 843 925 854 903 838Z',
    'M315 813L358 794 388 771 425 777 450 759 469 780 461 803 438 821 428 842 394 843 365 873 322 880 294 851Z',
    'M515 747L543 714 580 713 604 728 606 762 583 783 566 800 541 791 515 801 501 775Z',
    'M1418 169L1454 151 1498 152 1510 172 1551 193 1568 238 1543 270 1500 252 1472 225 1437 219Z',
    'M315 94L342 47 379 42 407 8 449 20 474 8 496 24 469 64 442 78 418 112 391 109 358 131 329 127Z'
  ];

  const lakes = [
    // Hussain Sagar, Osman Sagar, Himayat Sagar, Durgam Cheruvu and nearby smaller tanks.
    'M1115 612C1123 606 1130 604 1135 613L1140 615 1148 631Q1151 640 1146 646L1126 666Q1116 669 1115 659L1117 650 1110 641 1114 633Z',
    'M579 729L591 731 595 720 604 724 610 734 625 727 630 735 649 735 652 744 677 746Q684 747 681 754L666 772 652 776 651 792 640 795 633 782 620 788 618 776 605 773 606 760 590 757 584 745Z',
    'M771 872Q782 867 790 872L803 869 816 879 841 884 846 894 838 905 817 912 805 933 786 936 786 928 789 919 773 925 764 920 771 903 759 898 766 886Z',
    'M859 606L866 601 872 605 880 604 885 611 881 619 874 619 868 628 865 622 860 622Z',
    'M1051 841L1060 834 1071 839 1075 851 1062 860 1055 854 1047 853Z',
    'M397 462L408 452 425 454 428 465 415 476 403 473 393 478Z',
    'M768 405L790 395 795 399 792 409 782 421 766 424 772 416Z',
    'M1265 516L1276 507 1284 509 1286 517 1276 530 1263 532 1267 524Z',
    'M558 388L566 377 574 376 578 386 567 397 556 399Z',
    'M968 381L975 373 988 370 989 376 982 385 970 390Z',
    'M1251 284L1259 274 1271 270 1275 277 1268 286 1255 293Z',
    'M551 647L556 638 566 635 571 640 566 647 559 652Z'
  ];

  const streams = [
    'M631 759C693 758 698 737 737 748S792 754 818 741 857 725 891 736 945 770 987 767 1047 752 1076 764 1120 786 1161 779 1226 753 1269 762 1300 773 1345 756 1437 738 1491 752 1590 760 1650 742 1770 741 1840 719',
    'M808 900C832 871 859 888 883 866S902 833 933 828 956 784 985 768'
  ];

  const roads = [
    // Outer Ring Road, national corridors and principal radial routes.
    ['ring', 'M523 25C499 90 493 138 506 200S513 291 526 337 541 405 570 446 607 481 628 515 663 561 704 594 750 632 764 671 773 736 802 774 829 814 865 857 910 910 960 943 1060 997 1120 1006 1210 1009 1296 982 1434 927 1493 868 1540 786 1564 709 1571 594 1553 508 1515 423 1472 344 1394 242 1335 200'],
    ['major', 'M-60 192C99 242 160 275 240 293S375 315 444 355 552 406 612 431 708 461 774 483 854 496 893 517 967 557 1015 601 1044 638 1080 672 1144 714 1184 759 1234 815 1284 861 1437 971 1523 1063'],
    ['major', 'M1131 -80C1105 47 1082 127 1055 204S985 322 990 390 1004 474 1035 527 1078 591 1100 617 1092 662 1095 703 1092 756 1074 788 1026 868 1016 913 1007 1010 985 1187'],
    ['major', 'M730 560C764 561 799 570 829 593S863 636 896 655 933 670 970 681 1034 685 1082 701'],
    ['major', 'M1110 703C1169 693 1218 670 1264 635S1323 570 1383 531 1478 486 1526 452 1596 386 1661 354'],
    ['secondary', 'M260 615C327 633 366 629 417 606S488 576 533 585 594 600 643 590 693 562 734 559 782 531 815 511 880 484 902 457'],
    ['secondary', 'M445 352C461 409 446 457 409 505S355 585 360 628 398 694 393 737 367 836 381 892'],
    ['secondary', 'M634 151C667 242 705 277 732 310S763 379 774 408 799 451 835 493 865 541 857 572 843 606 856 631 876 657 874 697'],
    ['secondary', 'M379 418C441 458 485 474 547 472S662 458 704 433 742 405 789 379 838 343 888 337 954 316 994 279'],
    ['secondary', 'M530 597C574 640 609 652 660 657S735 646 760 622 801 582 842 577 906 578 951 561 1016 529 1041 483'],
    ['secondary', 'M648 735C688 700 726 697 766 704S823 730 867 717 918 698 955 677 976 642 1002 629 1050 619 1096 622'],
    ['secondary', 'M800 778C842 773 873 785 907 805S978 836 1021 831 1069 810 1110 810 1201 839 1245 849'],
    ['secondary', 'M1020 591C1055 563 1113 556 1161 559S1235 574 1282 566 1352 527 1383 531'],
    ['secondary', 'M1101 610C1131 591 1164 604 1177 634S1194 692 1181 726 1160 775 1178 813 1213 875 1208 925'],
    ['secondary', 'M502 220C567 247 608 248 655 230S732 206 783 228 861 248 907 236 985 203 1055 204'],
    ['secondary', 'M791 496C764 519 740 544 723 576S700 638 671 668 632 702 625 728'],
    ['secondary', 'M1115 660C1150 640 1180 625 1218 612S1287 606 1324 581 1383 568 1411 585'],
    ['secondary', 'M911 382C920 429 920 460 941 483S968 524 968 560 958 612 951 637'],
    ['secondary', 'M-45 827C122 801 238 778 323 736S472 667 530 597'],
    ['secondary', 'M848 89C891 140 895 201 887 253S864 338 820 383']
  ];

  // Type sets display priority and visual hierarchy independently of feature order.
  const labels = [
    ['Hyderabad', 78.478, 17.391, 'city'],
    ['Secunderabad', 78.507, 17.454, 'town'], ['Gachibowli', 78.341, 17.438, 'town'],
    ['Kukatpally', 78.402, 17.492, 'town'], ['Patancheru', 78.265, 17.532, 'town'],
    ['Shankarpally', 78.129, 17.453, 'town'], ['Shadnagar', 78.197, 17.070, 'town'],
    ['Medchal', 78.477, 17.638, 'town'], ['Shamirpet', 78.57, 17.598, 'town'],
    ['Uppal', 78.559, 17.405, 'town'], ['Shamshabad', 78.397, 17.270, 'town'],
    ['Hussain Sagar', 78.487, 17.423, 'water'], ['Osman Sagar', 78.293, 17.379, 'water'],
    ['Himayat Sagar', 78.360, 17.329, 'water'], ['Musi River', 78.55, 17.378, 'water'],
    ['Kompally',78.487,17.542,'area'], ['Chandanagar',78.318,17.493,'area'],
    ['Kollur',78.216,17.465,'area'], ['Narsingi',78.353,17.385,'area'],
    ['Tellapur',78.284,17.455,'area'], ['Jubilee Hills',78.409,17.432,'area'],
    ['BHEL',78.297,17.500,'area'], ['Gandipet',78.314,17.386,'area'],
    ['Miyapur',78.352,17.509,'area'], ['Gundlapochampally',78.47,17.582,'area'],
    ['Kondapur',78.358,17.466,'area'], ['Gopanpally',78.295,17.425,'area'],
    ['Bolarum',78.515,17.519,'area'], ['Dundigal',78.398,17.611,'area'],
    ['Moinabad',78.275,17.326,'area'], ['HITEC City',78.383,17.452,'area'],
    ['Ameenpur',78.323,17.551,'area'], ['Sangareddy',78.082,17.617,'area'],
    ['NH 65',78.280,17.512,'route'], ['NH 44',78.447,17.553,'route'],
    ['ORR',78.313,17.448,'route'], ['NH 65',78.531,17.350,'route'],
    ['ORR',78.236,17.556,'route'], ['NH 44',78.44,17.314,'route']
  ];

  const css = [
    '.land-overview{position:absolute;inset:0;overflow:hidden;isolation:isolate;background:#e8e9dd;touch-action:none;user-select:none;cursor:grab;color:#314e44;font-family:Inter,Arial,sans-serif}',
    '.land-overview.is-dragging{cursor:grabbing}.land-overview:focus-visible{outline:2px solid #28785b;outline-offset:-2px}',
    '.land-overview .lo-sheet,.land-overview .lo-labels,.land-overview .lo-pins{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:hidden}',
    '.land-overview .lo-label{position:absolute;transform:translate(-50%,-50%);white-space:nowrap;color:#737c70;font-size:10px;letter-spacing:.075em;text-transform:uppercase;font-weight:550;text-shadow:0 1px 2px #f2f3e9,-1px 0 2px #f2f3e9,1px 0 2px #f2f3e9}',
    '.land-overview .lo-town{color:#646f61;font-size:11px;font-weight:620;letter-spacing:.105em}',
    '.land-overview .lo-city{color:#545f55;font-size:clamp(19px,2.4vw,30px);letter-spacing:.018em;font-weight:580;text-transform:none}',
    '.land-overview .lo-water{font-family:Georgia,serif;color:#527e87;letter-spacing:.025em;text-transform:none;font-style:italic;font-size:11px;font-weight:normal;text-shadow:0 1px 2px #e9f2ed}',
    '.land-overview .lo-route{font-size:8px;letter-spacing:.025em;font-weight:650;background:#f8f4e5;border:1px solid #cfc9a9;color:#88815e;border-radius:3px;padding:1px 3px;text-shadow:none}',
    '.land-overview .lo-pin{pointer-events:auto;position:absolute;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;white-space:nowrap;cursor:pointer;border:0;background:none;box-shadow:none;border-radius:0;padding:0 3px 2px;transform:translate(-50%,-100%);font:inherit;color:#244f43;line-height:1;text-align:center;appearance:none}',
    '.land-overview .lo-pin-value{position:relative;display:block;padding:6px 9px;border:1px solid #f1f5e9;border-radius:12px;background:#245646;color:#fff;box-shadow:0 2px 4px #26463742;font:650 11px/1.1 Inter,Arial,sans-serif;letter-spacing:.01em}',
    '.land-overview .lo-pin-value::after{content:"";position:absolute;left:50%;bottom:-4px;width:6px;height:6px;background:inherit;transform:translateX(-50%) rotate(45deg);border-right:1px solid #f1f5e9;border-bottom:1px solid #f1f5e9}',
    '.land-overview .lo-pin-name{position:absolute;top:100%;color:#2f4b3e;white-space:nowrap;font:650 10.5px/1.3 Inter,Arial,sans-serif;text-shadow:0 0 3px #fff,1px 1px 2px #fff,-1px -1px 2px #fff,0 1px 1px #fff}',
    '.land-overview .lo-pin:hover .lo-pin-value,.land-overview .lo-pin:focus-visible .lo-pin-value,.land-overview .lo-pin[aria-pressed="true"] .lo-pin-value{background:#0d5e47;outline:2px solid #81b59a;box-shadow:0 2px 7px #24534165}',
    '.land-overview .lo-pin:focus-visible{outline:none}.land-overview .lo-pin:hover,.land-overview .lo-pin:focus-visible,.land-overview .lo-pin[aria-pressed="true"]{z-index:3}'
  ].join('\n');

  let instanceCount = 0;
  function drawTerrain(world) {
    node('rect', { x: -600, y: -400, width: 3150, height: 2300, fill: '#f1f1e6' }, world);
    cityBlocks(world);
    for (const d of reserves) node('path', { d, fill: '#c7d8ba', stroke: '#c2d1b6', 'stroke-width': 1.4 }, world);
    // Relief lines are clipped to the green reserves to keep the urban grid clear.
    const terrainId = 'lo-reserves-' + (++instanceCount);
    const defs = node('defs', {}, world);
    const clip = node('clipPath', { id: terrainId }, defs);
    node('path', { d: reserves.join(' ') }, clip);
    const relief = node('g', { 'clip-path': 'url(#' + terrainId + ')' }, world);
    const contours = [];
    for (let i = -50; i < 70; i++) {
      const y = i * 11;
      contours.push('M-300 ' + y + 'q145 82 287 46t268 17t297 -10t310 0t283 36t292 -21t320 14');
    }
    node('path', { d: contours.join(' '), fill: 'none', stroke: '#b4c8a7', opacity: .62, 'stroke-width': 1 }, relief);
    for (const d of streams) node('path', { d, fill: 'none', stroke: '#a7cdd0', 'stroke-width': 5, 'stroke-linecap': 'round' }, world);
    for (const d of lakes) node('path', { d, fill: '#a9cfd2', stroke: '#9fc3c3', 'stroke-width': 1.4, 'stroke-linejoin': 'round' }, world);
    const styles = { secondary: [4.5, 2.6, '#cecfbc', '#faf9ef'], major: [7.4, 4.7, '#c8c9b3', '#fcf4d1'], ring: [9, 5.2, '#c8c4a5', '#f4e5b7'] };
    for (const kind of ['secondary', 'major', 'ring']) {
      const [outer, inner, casing, fill] = styles[kind];
      const sameRoads = roads.filter(([type]) => type === kind).map(([, d]) => d).join(' ');
      const base = { d: sameRoads, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
      node('path', { ...base, stroke: casing, 'stroke-width': outer }, world);
      node('path', { ...base, stroke: fill, 'stroke-width': inner }, world);
      if (kind === 'ring') node('path', { ...base, stroke: '#dfd3a7', 'stroke-width': .85 }, world);
    }
  }

  function latestRate(observations = []) {
    let latest;
    let latestDate = -Infinity;
    for (const observation of observations) {
      const rate = Number(observation.rate);
      const stamp = Date.parse(observation.date || '');
      const date = Number.isFinite(stamp) ? stamp : -Infinity;
      if (Number.isFinite(rate) && rate > 0 && date >= latestDate) {
        latest = rate;
        latestDate = date;
      }
    }
    return latest;
  }

  window.startLandOverviewMap = function ({ element, localities, onPreview, onSelect, onOutside }) {
    const root = document.createElement('div');
    root.className = 'land-overview';
    root.tabIndex = 0;
    root.setAttribute('role', 'region');
    root.setAttribute('aria-label', 'Hyderabad locality overview map. Use arrow keys to pan and plus or minus to zoom.');
    const style = document.createElement('style');
    style.textContent = css;
    root.appendChild(style);
    const svg = node('svg', { class: 'lo-sheet', 'aria-hidden': 'true' }, root);
    const world = node('g', {}, svg);
    drawTerrain(world);
    const labelLayer = document.createElement('div');
    labelLayer.className = 'lo-labels';
    labelLayer.setAttribute('aria-hidden', 'true');
    const pinLayer = document.createElement('div');
    pinLayer.className = 'lo-pins';
    root.append(labelLayer, pinLayer);
    element.appendChild(root);

    const points = localities.filter(l => Number.isFinite(l.lat) && Number.isFinite(l.lng)).map(l => ({ ...l, ...project(l.lng, l.lat) }));
    const covered = new Set(points.map(p => p.name.toLowerCase()));
    const contextLabels = labels.filter(([name]) => !covered.has(name.toLowerCase())).map(([name, lng, lat, type]) => {
      const el = document.createElement('span');
      el.className = 'lo-label lo-' + type;
      el.textContent = name;
      labelLayer.appendChild(el);
      return { ...project(lng, lat), el, type };
    });
    let active = null;
    let zoomFactor = 1;
    let width = 1;
    let height = 1;
    let fitScale = 1;
    let center = { x: 0, y: 0 };
    let homeCenter = { x: 0, y: 0 };
    let moved = false;
    let frame = 0;
    let destroyed = false;
    let drag = null;
    let skipClick = false;
    const fields = new Map();
    const formatRate = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });

    function screen(p) {
      const scale = fitScale * zoomFactor;
      return { x: width / 2 + (p.x - center.x) * scale, y: height / 2 + (p.y - center.y) * scale };
    }

    points.forEach(p => {
      const el = document.createElement('button');
      el.className = 'lo-pin';
      el.type = 'button';
      el.dataset.locality = p.id;
      el.setAttribute('aria-pressed', 'false');
      const value = document.createElement('span');
      value.className = 'lo-pin-value';
      const rate = latestRate(p.observations);
      value.textContent = rate ? '₹' + formatRate.format(rate) : p.name;
      const name = document.createElement('span');
      name.className = 'lo-pin-name';
      if (rate) name.textContent = p.name + ' · Auction';
      el.setAttribute('aria-label', rate ? p.name + ', historical auction average ₹' + formatRate.format(rate) + ' per square yard' : p.name);
      el.append(value, name);
      pinLayer.appendChild(el);
      const info = { p, el, value, name, pos: { x: 0, y: 0 } };
      fields.set(p.id, info);
      const preview = () => onPreview?.(p.id, { ...info.pos });
      el.addEventListener('pointerenter', e => { if (e.pointerType !== 'touch' && !drag) preview(); });
      el.addEventListener('pointerleave', () => onPreview?.(null));
      el.addEventListener('focus', preview);
      el.addEventListener('blur', () => onPreview?.(null));
      el.addEventListener('click', e => { e.stopPropagation(); onSelect?.(p.id, { ...info.pos }); });
    });

    const overlaps = (a, b) => a.l < b.r && a.r > b.l && a.t < b.b && a.b > b.t;
    function render() {
      frame = 0;
      const scale = fitScale * zoomFactor;
      world.setAttribute('transform', 'translate(' + (width / 2 - center.x * scale) + ' ' + (height / 2 - center.y * scale) + ') scale(' + scale + ')');
      const used = [];
      const leaders = [];
      for (const field of fields.values()) {
        const pos = screen(field.p);
        const half = Math.max(field.el.offsetWidth, field.name.offsetWidth) / 2 + 4;
        let markY = pos.y;
        const boxAt = y => ({ l: pos.x - half, r: pos.x + half, t: y - 30, b: y + 16 });
        if (used.some(box => overlaps(boxAt(pos.y), box))) {
          for (const step of [-1, 1, -2, 2, -3, 3, -4, 4]) {
            const candidate = pos.y + step * 47;
            if (candidate >= 32 && candidate <= height - 16 && !used.some(box => overlaps(boxAt(candidate), box))) {
              markY = candidate;
              break;
            }
          }
        }
        if (markY !== pos.y) {
          leaders.push('M' + pos.x + ' ' + pos.y + 'L' + pos.x + ' ' + (markY < pos.y ? markY + 14 : markY - 28));
        }
        field.pos = { x: pos.x, y: markY };
        field.el.style.left = pos.x + 'px';
        field.el.style.top = markY + 'px';
        used.push(boxAt(markY));
      }
      leaderLine.setAttribute('d', leaders.join(''));
      for (const item of contextLabels) {
        const p = screen(item);
        const w = item.el.offsetWidth, h = item.el.offsetHeight;
        const box = { l: p.x - w / 2 - 7, r: p.x + w / 2 + 7, t: p.y - h / 2 - 3, b: p.y + h / 2 + 3 };
        const visible = box.l >= 0 && box.r <= width && box.t >= 0 && box.b <= height && !used.some(other => overlaps(box, other));
        item.el.style.visibility = visible ? 'visible' : 'hidden';
        if (visible) {
          item.el.style.left = p.x + 'px';
          item.el.style.top = p.y + 'px';
          used.push(box);
        }
      }
    }
    const leaderLine = node('path', { fill: 'none', stroke: '#5b8676', 'stroke-width': 1.5, 'stroke-dasharray': '2,2' }, svg);
    function schedule() {
      if (!frame && !destroyed) frame = requestAnimationFrame(render);
    }

    function resize() {
      width = Math.max(1, root.clientWidth);
      height = Math.max(1, root.clientHeight);
      // Anchor the overview on greater Hyderabad, while always fitting supplied localities.
      const limits = points.concat([project(78.22, 17.545), project(78.50, 17.366)]);
      const xs = limits.map(p => p.x), ys = limits.map(p => p.y);
      const left = Math.min(...xs), right = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys);
      fitScale = Math.max(.04, Math.min((width - Math.min(164, width * .29)) / (right - left), (height - Math.min(152, height * .32)) / (bottom - top)));
      homeCenter = { x: (left + right) / 2, y: (top + bottom) / 2 };
      if (!moved) center = { ...homeCenter };
      schedule();
    }
    function zoomAt(delta, pos = { x: width / 2, y: height / 2 }) {
      const before = zoomFactor;
      zoomFactor = clamp(before * Math.pow(1.32, delta), .65, 6);
      center.x += (pos.x - width / 2) * (1 / before - 1 / zoomFactor) / fitScale;
      center.y += (pos.y - height / 2) * (1 / before - 1 / zoomFactor) / fitScale;
      moved = true;
      schedule();
    }
    function pan(dx, dy) {
      center.x -= dx / (fitScale * zoomFactor);
      center.y -= dy / (fitScale * zoomFactor);
      moved = true;
      schedule();
    }
    root.addEventListener('pointerdown', e => {
      if (e.button !== 0 || e.target.closest('button') || drag) return;
      drag = { id: e.pointerId, x: e.clientX, y: e.clientY, startX: e.clientX, startY: e.clientY };
      skipClick = false;
      root.setPointerCapture(e.pointerId);
    });
    root.addEventListener('pointermove', e => {
      if (!drag || e.pointerId !== drag.id) return;
      if (!skipClick && Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) < 4) return;
      root.classList.add('is-dragging');
      skipClick = true;
      pan(e.clientX - drag.x, e.clientY - drag.y);
      drag.x = e.clientX;
      drag.y = e.clientY;
    });
    const stopDrag = e => {
      if (!drag || e.pointerId !== drag.id) return;
      drag = null;
      root.classList.remove('is-dragging');
    };
    root.addEventListener('pointerup', stopDrag);
    root.addEventListener('pointercancel', stopDrag);
    root.addEventListener('lostpointercapture', stopDrag);
    root.addEventListener('click', e => {
      if (!skipClick && onOutside) {
        const rect = root.getBoundingClientRect();
        const scale = fitScale * zoomFactor;
        const x = center.x + (e.clientX - rect.left - width / 2) / scale;
        const y = center.y + (e.clientY - rect.top - height / 2) / scale;
        onOutside({lng: origin.lng + x / scalePerDegree.lng, lat: origin.lat - y / scalePerDegree.lat});
      }
      skipClick = false;
    });
    root.addEventListener('wheel', e => {
      e.preventDefault();
      const rect = root.getBoundingClientRect();
      zoomAt(clamp(-e.deltaY / (e.deltaMode === 1 ? 3 : 110), -1, 1), { x: e.clientX - rect.left, y: e.clientY - rect.top });
    }, { passive: false });
    root.addEventListener('keydown', e => {
      if (e.target !== root) return;
      const arrows = { ArrowLeft: [50, 0], ArrowRight: [-50, 0], ArrowUp: [0, 50], ArrowDown: [0, -50] };
      if (arrows[e.key]) { e.preventDefault(); pan(...arrows[e.key]); }
      if (['+', '=', '-'].includes(e.key)) { e.preventDefault(); zoomAt(e.key === '-' ? -1 : 1); }
    });

    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null;
    observer?.observe(root);
    if (!observer) window.addEventListener('resize', resize);
    resize();
    const api = {
      setActive(id) {
        if (fields.has(active)) fields.get(active).el.setAttribute('aria-pressed', 'false');
        active = id;
        if (fields.has(active)) fields.get(active).el.setAttribute('aria-pressed', 'true');
      },
      focus(id) {
        const field = fields.get(id);
        if (!field) return;
        api.setActive(id);
        moved = true;
        center = { x: field.p.x, y: field.p.y };
        zoomFactor = Math.max(zoomFactor, 1.75);
        schedule();
      },
      reset() {
        moved = false;
        center = { ...homeCenter };
        zoomFactor = 1;
        schedule();
      },
      zoom: zoomAt,
      destroy() {
        destroyed = true;
        cancelAnimationFrame(frame);
        observer?.disconnect();
        window.removeEventListener('resize', resize);
        root.remove();
      }
    };
    return api;
  };
})();
