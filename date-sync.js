(function () {
  var BN_DIGITS = '০১২৩৪৫৬৭৮৯';
  var BD_OFFSET_MS = 6 * 3600 * 1000;
  var DAY_MS = 86400 * 1000;

  function toBn(val) {
    return String(val).replace(/\d/g, function (d) { return BN_DIGITS[+d]; });
  }

  function pad2(n) {
    return n < 10 ? '0' + n : String(n);
  }

  /* Compute current date & time components in Asia/Dhaka (UTC+06:00) */
  function bdTodayParts(nowMs) {
    var ms = typeof nowMs === 'number' ? nowMs : Date.now();
    var shifted = new Date(ms + BD_OFFSET_MS);
    var y = shifted.getUTCFullYear();
    var m = shifted.getUTCMonth() + 1;
    var d = shifted.getUTCDate();
    var hh = shifted.getUTCHours();
    var mm = shifted.getUTCMinutes();
    var isoDate = y + '-' + pad2(m) + '-' + pad2(d);
    var dayIndex = Math.floor((ms + BD_OFFSET_MS) / DAY_MS);
    return {
      ms: ms,
      year: y,
      month: m,
      day: d,
      hour: hh,
      minute: mm,
      isoDate: isoDate,
      dayIndex: dayIndex,
      timeLabelBn: toBn(pad2(hh)) + ':' + toBn(pad2(mm))
    };
  }

  function isoToDayIndex(isoStr) {
    if (!isoStr || typeof isoStr !== 'string') return null;
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoStr);
    if (!m) return null;
    var utcMidnight = Date.UTC(+m[1], +m[2] - 1, +m[3]);
    return Math.floor(utcMidnight / DAY_MS);
  }

  function computeApplicationInfo(uni, nowMs) {
    var bd = bdTodayParts(nowMs);
    var sched = uni && uni.application_schedule;
    var noticeStatus = (uni && uni.notice_status) || (sched ? 'published' : 'pending');

    if (!sched || !sched.start || !sched.end) {
      return {
        bucket: 'pending',
        noticeStatus: noticeStatus,
        badgeText: 'পূর্ণ বিজ্ঞপ্তি অপেক্ষমাণ',
        countdownText: 'আবেদনের তারিখ অপেক্ষমাণ',
        daysRemaining: null
      };
    }

    var startMs = Date.parse(sched.start);
    var endMs = Date.parse(sched.end);
    var startDay = isoToDayIndex(sched.start);
    var endDay = isoToDayIndex(sched.end);

    if (bd.ms < startMs) {
      var daysToStart = startDay != null ? Math.max(0, startDay - bd.dayIndex) : Math.ceil((startMs - bd.ms) / DAY_MS);
      var startTxt = daysToStart === 0 ? 'আজই শুরু' : (daysToStart === 1 ? 'আগামীকাল শুরু' : toBn(daysToStart) + ' দিন পর শুরু');
      return {
        bucket: 'upcoming',
        noticeStatus: noticeStatus,
        badgeText: 'আবেদন আসন্ন',
        countdownText: startTxt,
        daysRemaining: daysToStart
      };
    }

    if (bd.ms <= endMs) {
      var daysLeft = endDay != null ? Math.max(0, endDay - bd.dayIndex) : Math.floor((endMs - bd.ms) / DAY_MS);
      var leftTxt = daysLeft === 0 ? 'আজই শেষ দিন' : (daysLeft === 1 ? 'আর ১ দিন বাকি' : 'আর ' + toBn(daysLeft) + ' দিন বাকি');
      var newStartEnd = sched.new_start_end || sched.new_application_cutoff;
      if (newStartEnd && bd.ms > Date.parse(newStartEnd)) {
        return {
          bucket: 'open',
          noticeStatus: noticeStatus,
          badgeText: 'নতুন আবেদন শুরু শেষ; জমা চলছে',
          countdownText: 'জমা ' + leftTxt,
          daysRemaining: daysLeft
        };
      }
      return {
        bucket: 'open',
        noticeStatus: noticeStatus,
        badgeText: 'আবেদন চলছে',
        countdownText: leftTxt,
        daysRemaining: daysLeft
      };
    }

    return {
      bucket: 'closed',
      noticeStatus: noticeStatus,
      badgeText: 'আবেদনের সময় শেষ',
      countdownText: 'আবেদন সমাপ্ত',
      daysRemaining: -1
    };
  }

  function computeExamInfo(uni, nowMs) {
    var bd = bdTodayParts(nowMs);
    var sortDate = uni && uni.exam_sort_date;
    var examDay = isoToDayIndex(sortDate);
    if (examDay == null) {
      return { state: 'tbd', label: 'পরীক্ষার তারিখ অপেক্ষমাণ', daysUntil: null };
    }
    var diff = examDay - bd.dayIndex;
    if (diff > 1) {
      return { state: 'upcoming', label: 'পরীক্ষা ' + toBn(diff) + ' দিন বাকি', daysUntil: diff };
    }
    if (diff === 1) {
      return { state: 'soon', label: 'আগামীকাল পরীক্ষা', daysUntil: 1 };
    }
    if (diff === 0) {
      return { state: 'today', label: 'আজ ভর্তি পরীক্ষা', daysUntil: 0 };
    }
    return { state: 'past', label: 'প্রথম পরীক্ষা শুরু/সম্পন্ন', daysUntil: diff };
  }

  function computeAdmitInfo(uni, nowMs) {
    var bd = bdTodayParts(nowMs);
    var adm = uni && uni.admit_schedule;
    if (!adm || !adm.start || !adm.end) {
      return { state: 'none', label: '', daysUntil: null };
    }
    /* Unit-specific windows (e.g. JnU's A unit) take priority until they close,
       so the chip never shows the later overall deadline for an earlier unit. */
    var unitPrefix = '';
    var windows = adm.windows || [];
    for (var w = 0; w < windows.length; w++) {
      if (bd.ms <= Date.parse(windows[w].end)) {
        unitPrefix = windows[w].unit + ' · ';
        adm = windows[w];
        break;
      }
    }
    var startMs = Date.parse(adm.start);
    var endMs = Date.parse(adm.end);
    var startDay = isoToDayIndex(adm.start);
    var endDay = isoToDayIndex(adm.end);

    if (bd.ms < startMs) {
      var dStart = startDay != null ? Math.max(0, startDay - bd.dayIndex) : Math.ceil((startMs - bd.ms) / DAY_MS);
      var lbl = dStart === 0 ? 'প্রবেশপত্র আজই শুরু' : (dStart === 1 ? 'প্রবেশপত্র আগামীকাল শুরু' : 'প্রবেশপত্র ' + toBn(dStart) + ' দিন পর');
      return { state: dStart <= 14 ? 'soon' : 'upcoming', label: unitPrefix + lbl, daysUntil: dStart };
    }
    if (bd.ms <= endMs) {
      var dLeft = endDay != null ? Math.max(0, endDay - bd.dayIndex) : Math.floor((endMs - bd.ms) / DAY_MS);
      var openLbl = dLeft === 0 ? 'প্রবেশপত্র আজই শেষ' : 'প্রবেশপত্র চলছে (' + toBn(dLeft) + ' দিন বাকি)';
      return { state: 'open', label: unitPrefix + openLbl, daysUntil: dLeft };
    }
    return { state: 'closed', label: 'প্রবেশপত্র সময় সমাপ্ত', daysUntil: -1 };
  }

  /* Shared JSON loader */
  var cachedPromise = null;
  function loadUniversities() {
    if (cachedPromise) return cachedPromise;
    cachedPromise = fetch('data/universities.json').then(function (res) {
      if (!res.ok) throw new Error('HTTP ' + res.status);
      return res.json();
    });
    return cachedPromise;
  }

  /* 1. Sync & live countdowns on index.html */
  function initHomeSync(data) {
    var section = document.querySelector('section.cards');
    var controls = document.querySelector('.card-controls');
    if (!section || !controls) return;

    var byShort = {};
    (data.universities || []).forEach(function (u) { byShort[u.short] = u; });

    var activeBucket = 'all';
    var bar = document.getElementById('autoSyncBar');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'autoSyncBar';
      bar.className = 'sync-bar';
      bar.setAttribute('role', 'region');
      bar.setAttribute('aria-label', 'স্বয়ংক্রিয় তারিখ ও বিজ্ঞপ্তি সিঙ্ক ফিল্টার');
      controls.insertAdjacentElement('afterend', bar);
    }

    function syncCardDom(nowMs) {
      var cards = Array.prototype.slice.call(section.querySelectorAll('article.card'));
      var counts = { all: cards.length, open: 0, upcoming: 0, pending: 0, closed: 0 };

      cards.forEach(function (card) {
        var short = card.getAttribute('data-file') || '';
        var u = byShort[short];
        if (!u) return;

        /* Auto-sync the 6 canonical flash-rows & flash-meta from universities.json */
        var rows = card.querySelectorAll('.flash-summary .flash-row p');
        if (rows.length === 6) {
          var expectedVals = [
            u.card_apply_text || u.apply_window || '',
            u.fee || 'প্রকাশিত হয়নি (বিজ্ঞপ্তি অপেক্ষমাণ)',
            u.card_exam_text || u.exam_date || '',
            u.elig_summary || '',
            u.seats || '',
            u.exam_type || ''
          ];
          for (var i = 0; i < 6; i++) {
            var baseP = rows[i];
            if (i === 0) {
              /* Preserve or update base text + live countdown pill in row 0 */
              var baseSpan = baseP.querySelector('.apply-base-text');
              if (!baseSpan) {
                baseP.textContent = '';
                baseSpan = document.createElement('span');
                baseSpan.className = 'apply-base-text';
                baseP.appendChild(baseSpan);
              }
              if (baseSpan.textContent !== expectedVals[0]) {
                baseSpan.textContent = expectedVals[0];
              }
            } else if (baseP.textContent !== expectedVals[i]) {
              baseP.textContent = expectedVals[i];
            }
          }
        }

        var metaEl = card.querySelector('.flash-meta');
        if (metaEl && u.card_updated) {
          var srcPart = u.card_meta_source || ('সূত্রের তারিখ: ' + ((u.references && u.references.source_date) || 'প্রকাশিত হয়নি'));
          var expMeta = 'কার্ড আপডেট: ' + u.card_updated + ' · ' + srcPart;
          if (metaEl.textContent !== expMeta) {
            metaEl.textContent = expMeta;
          }
        }

        /* Sync optional যোগ্য তালিকা caveat & full unit table from universities.json */
        var metaAnchor = metaEl || card.querySelector('.notice-links');
        var caveat = card.querySelector('.flash-caveat');
        var expCav = u.card_shortlist_text || '';
        if (expCav) {
          if (!caveat && metaAnchor) {
            caveat = document.createElement('div');
            caveat.className = 'flash-caveat';
            metaAnchor.parentNode.insertBefore(caveat, metaAnchor);
          }
          if (caveat && caveat.textContent !== expCav) {
            caveat.textContent = expCav;
          }
        } else if (caveat && caveat.parentNode) {
          caveat.parentNode.removeChild(caveat);
        }

        /* Sync বিশেষ শর্ত / ফলাফল প্রকাশ / GPA note rows from universities.json — never placeholders */
        function syncNoteRow(cardEl, classKey, label, text) {
          var anchor = cardEl.querySelector('.flash-meta');
          var node = cardEl.querySelector('.flash-note.' + classKey);
          var t = (text || '').trim();
          if (t && anchor && anchor.parentNode) {
            if (!node) {
              node = document.createElement('div');
              node.className = 'flash-note ' + classKey;
              var b = document.createElement('b');
              b.textContent = label;
              var p = document.createElement('p');
              node.appendChild(b);
              node.appendChild(p);
              anchor.parentNode.insertBefore(node, anchor);
            }
            var pEl = node.querySelector('p');
            if (pEl && pEl.textContent !== t) {
              pEl.textContent = t;
            }
          } else if (node && node.parentNode) {
            node.parentNode.removeChild(node);
          }
        }
        syncNoteRow(card, 'special', 'বিশেষ শর্ত', u.special_condition || '');
        syncNoteRow(card, 'result-note', 'ফলাফল প্রকাশ', u.result_date || '');
        syncNoteRow(card, 'gpa-note', 'GPA যোগ্যতা', u.gpa_requirement || '');
        /* remove stale placeholder rows left by older builds */
        syncNoteRow(card, 'shortlist-note', 'যোগ্য তালিকা', '');

        var unitList = u.unit_list || [];
        var unitBlock = card.querySelector('.unit-block');
        if (unitList.length && metaAnchor) {
          var unitSig = unitList.map(function (r) {
            return [r.name, r.exam_date || '', r.exam_time || '', r.detail || '', r.fee || ''].join('\u0001');
          }).join('\u0002');
          if (!unitBlock) {
            unitBlock = document.createElement('div');
            unitBlock.className = 'unit-block';
            metaAnchor.parentNode.insertBefore(unitBlock, metaAnchor);
          }
          if (unitBlock.getAttribute('data-unit-sig') !== unitSig) {
            var hasFee = unitList.some(function (r) { return r.fee; });
            var table = document.createElement('table');
            table.className = hasFee ? 'unit-table has-fee' : 'unit-table';
            var thead = document.createElement('thead');
            var headRow = document.createElement('tr');
            [['th', 'uname', 'ইউনিট'], ['th', 'udetail', 'পরীক্ষা']].forEach(function (cfg) {
              var th = document.createElement(cfg[0]);
              th.className = cfg[1];
              th.textContent = cfg[2];
              headRow.appendChild(th);
            });
            if (hasFee) {
              var thFee = document.createElement('th');
              thFee.className = 'ufee';
              thFee.textContent = 'ফি';
              headRow.appendChild(thFee);
            }
            thead.appendChild(headRow);
            table.appendChild(thead);
            var tbody = document.createElement('tbody');
            unitList.forEach(function (r) {
              var tr = document.createElement('tr');
              tr.className = 'urow';
              var parts = [r.exam_date || '', r.exam_time || '', r.detail || ''].filter(Boolean);
              [[r.name, 'uname'], [parts.join(' · '), 'udetail'], [r.fee || '', 'ufee']].forEach(function (cfg) {
                if (cfg[1] === 'ufee' && !hasFee) return;
                var td = document.createElement('td');
                td.className = cfg[1];
                td.textContent = cfg[0];
                tr.appendChild(td);
              });
              tbody.appendChild(tr);
            });
            Array.prototype.forEach.call(tbody.children, function (tr, idx, arr) {
              if (idx === arr.length - 1) tr.className = 'urow last';
            });
            table.appendChild(tbody);
            unitBlock.setAttribute('data-unit-sig', unitSig);
            unitBlock.innerHTML = '';
            unitBlock.appendChild(table);
          }
        } else if (unitBlock && unitBlock.parentNode) {
          unitBlock.parentNode.removeChild(unitBlock);
        }

        var appInfo = computeApplicationInfo(u, nowMs);
        var examInfo = computeExamInfo(u, nowMs);
        var admitInfo = computeAdmitInfo(u, nowMs);

        counts[appInfo.bucket] = (counts[appInfo.bucket] || 0) + 1;
        if (u.notice_status === 'pending') {
          card.setAttribute('data-notice-pending', '1');
        } else {
          card.removeAttribute('data-notice-pending');
        }
        card.setAttribute('data-sync-bucket', appInfo.bucket);

        /* Add/update live countdown inside row 0 */
        if (rows.length >= 1) {
          var cdSpan = rows[0].querySelector('.deadline-countdown');
          if (!cdSpan) {
            cdSpan = document.createElement('span');
            rows[0].appendChild(document.createTextNode(' '));
            rows[0].appendChild(cdSpan);
          }
          cdSpan.className = 'deadline-countdown is-' + appInfo.bucket;
          cdSpan.textContent = appInfo.countdownText;
        }

        /* Add/update live exam countdown chip in .chips */
        var chips = card.querySelector('.chips');
        if (chips) {
          var exChip = chips.querySelector('.exam-status');
          if (!exChip) {
            exChip = document.createElement('span');
            chips.appendChild(exChip);
          }
          exChip.className = 'chip exam-status is-' + examInfo.state;
          exChip.textContent = examInfo.label;

          var admChip = chips.querySelector('.admit-status');
          if (admitInfo.state === 'open' || admitInfo.state === 'soon') {
            if (!admChip) {
              admChip = document.createElement('span');
              chips.appendChild(admChip);
            }
            admChip.className = 'chip admit-status is-' + admitInfo.state;
            admChip.textContent = admitInfo.label;
          } else if (admChip && admChip.parentNode) {
            admChip.parentNode.removeChild(admChip);
          }
        }

        /* Show verified portal check note on pending/partial notice cards */
        if ((u.notice_status === 'pending' || u.notice_status === 'partial') && u.portal_status_bn) {
          var pNote = card.querySelector('.portal-check-note');
          if (!pNote) {
            pNote = document.createElement('div');
            pNote.className = 'portal-check-note is-' + u.notice_status;
            var anchorRef = card.querySelector('.flash-meta');
            if (anchorRef && anchorRef.parentNode) {
              anchorRef.parentNode.insertBefore(pNote, anchorRef);
            }
          }
          pNote.textContent = u.portal_status_bn;
        }
      });

      var bd = bdTodayParts(nowMs);
      renderBar(counts, bd);
      applyFilter();
    }

    function renderBar(counts, bd) {
      var buttons = [
        { id: 'all', label: 'সব কার্ড', count: counts.all },
        { id: 'open', label: 'আবেদন চলছে', count: counts.open },
        { id: 'upcoming', label: 'আবেদন আসন্ন', count: counts.upcoming },
        { id: 'pending', label: 'পূর্ণ বিজ্ঞপ্তি অপেক্ষমাণ', count: counts.pending },
        { id: 'closed', label: 'আবেদনের সময় শেষ', count: counts.closed }
      ];

      bar.innerHTML = '';
      var head = document.createElement('div');
      head.className = 'sync-bar-head';
      head.innerHTML = '<span class="sync-dot" aria-hidden="true"></span>' +
        '<span><b>স্বয়ংক্রিয় সূচি সিঙ্ক</b> (ঢাকা সময় ' + bd.timeLabelBn + ' · তথ্য হালনাগাদ: ' + (data.updated || '১ ডিসেম্বর ২০২৬') + ')</span>';
      bar.appendChild(head);

      var group = document.createElement('div');
      group.className = 'sync-pills';
      buttons.forEach(function (b) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'sync-pill' + (activeBucket === b.id ? ' active' : '');
        btn.setAttribute('data-bucket', b.id);
        btn.setAttribute('aria-pressed', activeBucket === b.id ? 'true' : 'false');
        btn.textContent = b.label + ' (' + toBn(b.count) + ')';
        btn.addEventListener('click', function () {
          activeBucket = b.id;
          renderBar(counts, bd);
          applyFilter();
        });
        group.appendChild(btn);
      });
      bar.appendChild(group);
    }

    function updateCount() {
      var countEl = document.getElementById('cardCount');
      var emptyEl = document.getElementById('noCards');
      var cards = Array.prototype.slice.call(section.querySelectorAll('article.card'));
      var visible = 0;
      cards.forEach(function (card) { if (!card.hidden) visible++; });
      if (countEl) {
        countEl.textContent = visible === cards.length
          ? 'মোট ' + toBn(cards.length) + 'টি কার্ড'
          : toBn(visible) + ' / ' + toBn(cards.length) + 'টি কার্ড';
      }
      if (emptyEl) emptyEl.hidden = visible !== 0;
    }

    function applyFilter() {
      /* home.js owns search/sort/visibility on the index page; let it render so
         we don't race and overwrite its sort or its bucket-aware visibility. */
      if (typeof window.__admissionHomeRender === 'function') {
        window.__admissionHomeRender();
        updateCount();
        return;
      }
      var searchEl = document.getElementById('cardSearch');
      var countEl = document.getElementById('cardCount');
      var emptyEl = document.getElementById('noCards');
      var q = searchEl ? (searchEl.value || '').trim().toLowerCase() : '';
      var cards = Array.prototype.slice.call(section.querySelectorAll('article.card'));
      var visible = 0;

      cards.forEach(function (card) {
        var short = card.getAttribute('data-file') || '';
        var u = byShort[short];
        var hay = [
          card.getAttribute('data-uni') || '',
          short,
          card.textContent || '',
          u ? u.name_bn : '',
          u ? u.name_en : ''
        ].join(' ').toLowerCase();

        var matchSearch = !q || hay.indexOf(q) !== -1;
        var bucket = card.getAttribute('data-sync-bucket') || 'all';
        var matchBucket = activeBucket === 'all' || bucket === activeBucket;
        var show = matchSearch && matchBucket;
        card.hidden = !show;
        if (show) visible++;
      });

      if (countEl) {
        countEl.textContent = visible === cards.length
          ? 'মোট ' + toBn(cards.length) + 'টি কার্ড'
          : toBn(visible) + ' / ' + toBn(cards.length) + 'টি কার্ড';
      }
      if (emptyEl) emptyEl.hidden = visible !== 0;
    }

    var searchEl = document.getElementById('cardSearch');
    var sortEl = document.getElementById('cardSort');
    if (searchEl) searchEl.addEventListener('input', function () { setTimeout(applyFilter, 0); });
    if (sortEl) sortEl.addEventListener('change', function () { setTimeout(applyFilter, 0); });

    syncCardDom(Date.now());
    setInterval(function () { syncCardDom(Date.now()); }, 60000);
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) syncCardDom(Date.now());
    });
  }

  /* 2. Live portal-check & pending notice tracker on calendar.html */
  function initCalendarSync(data) {
    var pendingBox = document.getElementById('pendingNotices');
    if (!pendingBox) return;

    function renderPending() {
      var qEl = document.getElementById('q');
      var uEl = document.getElementById('uni');
      var q = qEl ? qEl.value.trim().toLowerCase() : '';
      var uv = uEl ? uEl.value : '';
      if (uv) {
        pendingBox.innerHTML = '';
        return;
      }

      var list = (data.universities || []).filter(function (u) {
        return u.notice_status === 'pending' || u.notice_status === 'partial';
      }).filter(function (u) {
        if (!q) return true;
        var txt = (u.name_bn + ' ' + u.short + ' ' + (u.portal_status_bn || '') + ' ' + (u.exam_date || '')).toLowerCase();
        return txt.indexOf(q) !== -1;
      });

      if (!list.length) {
        pendingBox.innerHTML = '';
        return;
      }

      var html = '<article class="card p-butter"><div class="top"><div class="toprow"><div class="names">' +
        '<h2 class="bnname">পূর্ণ বিজ্ঞপ্তি অপেক্ষমাণ ও পোর্টাল যাচাইয়ের অবস্থা</h2>' +
        '<div class="enname">PENDING FULL CIRCULARS · PORTAL CHECK (' + (data.updated || '১ ডিসেম্বর ২০২৬') + ')</div>' +
        '</div><div class="sealwrap"><div class="seal"><span>' + toBn(list.length) + 'টি</span></div></div></div></div>' +
        '<div class="table-scroll"><table class="unit-table"><thead><tr><th>প্রতিষ্ঠান</th><th>পরীক্ষার সূচি</th><th>পোর্টাল যাচাইয়ের সর্বশেষ অবস্থা</th><th>বিস্তারিত</th></tr></thead><tbody>';

      list.forEach(function (u) {
        var stBadge = u.notice_status === 'partial'
          ? '<span class="sync-inline-tag partial">আংশিক ঘোষিত</span> '
          : '<span class="sync-inline-tag pending">বিজ্ঞপ্তি অপেক্ষমাণ</span> ';
        html += '<tr class="urow"><td><b>' + u.name_bn + '</b> (' + u.short + ')</td>' +
          '<td>' + (u.exam_date || 'পরে জানানো হবে') + '</td>' +
          '<td>' + stBadge + (u.portal_status_bn || '') + '</td>' +
          '<td><a href="' + u.details_page + '" target="_blank" rel="noopener">বিস্তারিত পাতা ↗</a></td></tr>';
      });

      html += '</tbody></table></div></article>';
      pendingBox.innerHTML = html;
    }

    ['q', 'uni', 'hp'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.addEventListener('input', renderPending);
    });
    renderPending();
  }

  /* 3. Live schedule summary & result-card status badges on eligibility.html */
  function initEligibilitySync(data) {
    var itemsWrap = document.getElementById('items');
    if (!itemsWrap) return;

    var byShort = {};
    (data.universities || []).forEach(function (u) { byShort[u.short] = u; });

    var hostPanel = document.getElementById('eligAutoSyncBox');
    if (hostPanel) {
      function renderEligBanner(nowMs) {
        var bd = bdTodayParts(nowMs);
        var openList = [];
        var upcomingList = [];
        var pendingCount = 0;
        (data.universities || []).forEach(function (u) {
          var info = computeApplicationInfo(u, nowMs);
          if (info.bucket === 'open') openList.push(u.short + ' (' + info.countdownText + ')');
          else if (info.bucket === 'upcoming') upcomingList.push(u.short + ' (' + info.countdownText + ')');
          else if (info.bucket === 'pending') pendingCount++;
        });
        hostPanel.innerHTML =
          '<b>লাইভ সূচি সিঙ্ক (ঢাকা সময় ' + bd.timeLabelBn + '):</b> ' +
          'চলমান আবেদন <b>' + toBn(openList.length) + 'টি</b>' +
          (openList.length ? ' — ' + openList.join(', ') : '') +
          ' · আসন্ন আবেদন <b>' + toBn(upcomingList.length) + 'টি</b>' +
          (upcomingList.length ? ' — ' + upcomingList.join(', ') : '') +
          ' · পূর্ণ বিজ্ঞপ্তি অপেক্ষমাণ <b>' + toBn(pendingCount) + 'টি</b>।';
      }
      renderEligBanner(Date.now());
      setInterval(function () { renderEligBanner(Date.now()); }, 60000);
    }

    function decorateItems() {
      var nowMs = Date.now();
      Array.prototype.slice.call(itemsWrap.querySelectorAll('.item[data-uni-short]')).forEach(function (box) {
        var short = box.getAttribute('data-uni-short');
        var u = byShort[short];
        if (!u) return;
        var info = computeApplicationInfo(u, nowMs);
        var existing = box.querySelector('.elig-sync-row');
        if (!existing) {
          existing = document.createElement('div');
          existing.className = 'elig-sync-row';
          box.appendChild(existing);
        }
        existing.innerHTML =
          '<span class="deadline-countdown is-' + info.bucket + '">' + info.badgeText + ' · ' + info.countdownText + '</span> ' +
          '<span class="elig-exam-txt">পরীক্ষা: ' + (u.exam_date || 'বিজ্ঞপ্তিতে জানানো হবে') + '</span> ' +
          (u.details_page ? '<a href="' + u.details_page + '" target="_blank" rel="noopener">বিস্তারিত বিজ্ঞপ্তি ↗</a>' : '');
      });
    }

    if (typeof MutationObserver !== 'undefined') {
      var obs = new MutationObserver(function () { decorateItems(); });
      obs.observe(itemsWrap, { childList: true });
    }
    decorateItems();
  }

  /* 4. Live countdown banner on detail pages (*-admission.html) */
  function initDetailPageSync(data) {
    if (document.querySelector('section.cards') || document.getElementById('items') || document.getElementById('applications')) {
      return;
    }
    var intro = document.querySelector('main .intro');
    if (!intro) return;
    var path = (typeof location !== 'undefined' && location.pathname) ? location.pathname.split('/').pop() : '';
    if (!path) return;
    var matched = null;
    (data.universities || []).forEach(function (u) {
      if (u.details_page === path) matched = u;
    });
    if (!matched) return;

    var banner = document.createElement('p');
    banner.className = 'detail-live-sync';
    intro.appendChild(banner);

    function updateBanner() {
      var nowMs = Date.now();
      var appInfo = computeApplicationInfo(matched, nowMs);
      var examInfo = computeExamInfo(matched, nowMs);
      banner.innerHTML =
        '<b>লাইভ সূচি (ঢাকা সময়):</b> ' +
        '<span class="deadline-countdown is-' + appInfo.bucket + '">' + appInfo.badgeText + ' (' + appInfo.countdownText + ')</span> · ' +
        '<span>' + examInfo.label + '</span>';
    }
    updateBanner();
    setInterval(updateBanner, 60000);
  }

  var api = {
    toBn: toBn,
    bdTodayParts: bdTodayParts,
    computeApplicationInfo: computeApplicationInfo,
    computeExamInfo: computeExamInfo,
    computeAdmitInfo: computeAdmitInfo
  };

  if (typeof window !== 'undefined') {
    window.AdmissionDateSync = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }

  if (typeof document !== 'undefined' && typeof fetch === 'function') {
    loadUniversities().then(function (data) {
      initHomeSync(data);
      initCalendarSync(data);
      initEligibilitySync(data);
      initDetailPageSync(data);
    }).catch(function () {
      /* Graceful degradation: static HTML remains readable */
    });
  }
})();
