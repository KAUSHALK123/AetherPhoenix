from __future__ import annotations

import re
from typing import Any

from playwright.async_api import Page


_AD_RE = re.compile(r"\b(?:sponsored|ad|learn more|visit site)\b|googleadservices", re.I)


async def group_page_items(page: Page) -> list[dict[str, Any]]:
    """
    Group page fragments into card-level items.
    Generic repeated-container detection + YouTube adapter (home, search, watch sidebar, shorts).
    Ordered row-major by visual bbox (top, then left).
    """
    raw = await page.evaluate(
        """() => {
            const items = [];
            const ytSelectors = [
                'ytd-rich-item-renderer',
                'ytd-video-renderer',
                'ytd-compact-video-renderer',
                'ytd-grid-video-renderer',
                'ytd-reel-item-renderer',
                'ytd-ad-slot-renderer',
                '.yt-card'
            ];
            let cards = Array.from(document.querySelectorAll(ytSelectors.join(',')));

            // Generic fallback: repeated sibling containers with a link + title text
            if (cards.length === 0) {
                const candidates = Array.from(document.querySelectorAll('article, [role="article"], li, .card, .item'));
                cards = candidates.filter(c => c.querySelector('a[href]') && (c.innerText || '').trim().length > 3);
            }

            for (let i = 0; i < cards.length; i++) {
                const card = cards[i];
                const rect = card.getBoundingClientRect();
                if (!rect || rect.width < 20 || rect.height < 20) continue;

                const tag = card.tagName.toLowerCase();
                const fullText = (card.innerText || '').trim();
                const html = card.innerHTML || '';

                const mainLink = card.querySelector('a#video-title-link, a#video-title, a#thumbnail, a[href]');
                const href = mainLink ? (mainLink.getAttribute('href') || '') : '';
                const titleEl = card.querySelector('#video-title, h3, h2, [role="heading"], .title');
                const title = (
                    (titleEl && (titleEl.getAttribute('title') || titleEl.getAttribute('aria-label') || titleEl.innerText)) ||
                    (mainLink && (mainLink.getAttribute('title') || mainLink.getAttribute('aria-label') || mainLink.innerText)) ||
                    fullText.split('\\n')[0] ||
                    ''
                ).trim();

                const chanEl = card.querySelector('#channel-name, ytd-channel-name, .channel, .author');
                const channel = (chanEl ? chanEl.innerText : '').trim();

                const isAd = (
                    tag === 'ytd-ad-slot-renderer' ||
                    Boolean(card.querySelector('[aria-label="Sponsored"], .ad-badge, [data-ad="true"]')) ||
                    /\\b(sponsored|visit site|learn more)\\b/i.test(fullText) ||
                    /googleadservices/i.test(href + ' ' + html)
                );

                let kind = 'video';
                if (isAd) kind = 'ad';
                else if (tag === 'ytd-reel-item-renderer' || /\\/shorts\\//i.test(href)) kind = 'short';
                else if (/list=/i.test(href) && !/watch\\?v=/i.test(href)) kind = 'playlist';

                items.push({
                    ref: 'card_' + (i + 1),
                    kind,
                    title,
                    channel,
                    href,
                    is_sponsored: isAd,
                    in_viewport: rect.bottom > 0 && rect.top < window.innerHeight,
                    bbox: { x: rect.x, y: rect.y, width: rect.width, height: rect.height },
                });
            }
            return items;
        }"""
    )

    # Sort row-major by visual position (top bucketed by 20px, then left)
    raw.sort(key=lambda it: (round(it["bbox"]["y"] / 20) * 20, it["bbox"]["x"]))
    for idx, it in enumerate(raw, start=1):
        it["index"] = idx
    return raw


def filter_countable_items(
    items: list[dict[str, Any]],
    include_ads: bool = False,
    include_shorts: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    countable: list[dict[str, Any]] = []
    notes: list[str] = []
    for it in items:
        if it.get("is_sponsored") and not include_ads:
            notes.append(f"Skipping a sponsored card: {it.get('title', '')[:40]}")
            continue
        k = it.get("kind", "video")
        if k == "short" and not include_shorts:
            continue
        if k in ("chip", "shelf-header"):
            continue
        countable.append(it)
    return countable, notes
