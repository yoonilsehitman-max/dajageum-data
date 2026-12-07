/**
 * 다자금 — 앱인토스 광고 연동 (@apps-in-toss/web-framework 3.x 공식 API)
 *
 * - 하단 배너: TossAds.initialize → TossAds.attachBanner('#toss-banner-slot')
 * - 전면형:   loadFullScreenAd → showFullScreenAd (같은 adGroupId)
 *
 * 토스 앱이 아닌 일반 브라우저(로컬 확인용)에서는 isSupported()가 false이거나
 * 브리지 호출이 던지므로 모두 조용히 건너뛴다.
 */
import {
  TossAds,
  loadFullScreenAd,
  showFullScreenAd,
  Share,
} from '@apps-in-toss/web-framework';

const BANNER_AD_GROUP_ID = 'ait.v2.live.07a27776dfd74719';
const INTERSTITIAL_AD_GROUP_ID = 'ait.v2.live.747df2c94bb4432c';
const BANNER_SLOT_ID = 'toss-banner-slot';

let bannerInitStarted = false;
let bannerAttached = false;
let bannerDestroy: (() => void) | null = null;

let interstitialLoading = false;
let interstitialLoaded = false;

function isSupported(fn: { isSupported?: () => boolean }): boolean {
  try {
    return typeof fn.isSupported === 'function' && fn.isSupported() === true;
  } catch {
    return false;
  }
}

function slotElement(): HTMLElement | null {
  return document.getElementById(BANNER_SLOT_ID);
}

function showSlot(): void {
  const el = slotElement();
  if (!el) return;
  el.classList.add('show');
  document.body.classList.add('has-toss-banner');
}

function hideSlot(): void {
  const el = slotElement();
  if (!el) return;
  el.classList.remove('show');
  document.body.classList.remove('has-toss-banner');
}

/** 하단 배너: 최초 1회만 초기화하고, 초기화 완료 후 슬롯에 부착한다. */
export function initBanner(): void {
  if (bannerInitStarted || bannerAttached) return;
  if (!isSupported(TossAds.initialize) || !isSupported(TossAds.attachBanner)) return;
  bannerInitStarted = true;

  TossAds.initialize({
    callbacks: {
      onInitialized: () => {
        const el = slotElement();
        if (!el || bannerAttached) return;
        showSlot();
        try {
          const result = TossAds.attachBanner(BANNER_AD_GROUP_ID, el, {
            theme: 'auto',
            variant: 'card',
            callbacks: {
              onNoFill: () => hideSlot(),
              onAdFailedToRender: () => hideSlot(),
            },
          });
          bannerDestroy = result && typeof result.destroy === 'function' ? result.destroy : null;
          bannerAttached = true;
        } catch (error) {
          bannerInitStarted = false;
          hideSlot();
          console.warn('[dajageum] attachBanner 실패', error);
        }
      },
      onInitializationFailed: (error) => {
        bannerInitStarted = false;
        hideSlot();
        console.warn('[dajageum] TossAds 초기화 실패', error);
      },
    },
  });
}

function showLoadedInterstitial(): void {
  if (!interstitialLoaded) return;
  interstitialLoaded = false;
  try {
    showFullScreenAd({
      options: { adGroupId: INTERSTITIAL_AD_GROUP_ID },
      onEvent: (event) => {
        if (event.type === 'dismissed' || event.type === 'failedToShow') {
          // 닫힌 뒤 다음 광고를 미리 불러둔다 (load → show → load → show)
          window.setTimeout(preloadInterstitial, 1500);
        }
      },
      onError: (error) => {
        console.warn('[dajageum] showFullScreenAd 실패', error);
      },
    });
  } catch (error) {
    console.warn('[dajageum] showFullScreenAd 호출 실패', error);
  }
}

/** 전면형 광고를 미리 불러둔다. (화면 노출은 하지 않음) */
export function preloadInterstitial(): void {
  if (interstitialLoaded || interstitialLoading) return;
  if (!isSupported(loadFullScreenAd) || !isSupported(showFullScreenAd)) return;
  interstitialLoading = true;
  try {
    loadFullScreenAd({
      options: { adGroupId: INTERSTITIAL_AD_GROUP_ID },
      onEvent: (event) => {
        if (event.type === 'loaded') {
          interstitialLoaded = true;
          interstitialLoading = false;
        }
      },
      onError: (error) => {
        interstitialLoading = false;
        console.warn('[dajageum] loadFullScreenAd 실패', error);
      },
    });
  } catch (error) {
    interstitialLoading = false;
    console.warn('[dajageum] loadFullScreenAd 호출 실패', error);
  }
}

/** 전면형 광고 노출. 준비돼 있으면 바로, 아니면 로드 후 노출한다. */
export function showInterstitial(): void {
  if (!isSupported(loadFullScreenAd) || !isSupported(showFullScreenAd)) return;
  if (interstitialLoaded) {
    showLoadedInterstitial();
    return;
  }
  if (interstitialLoading) return; // 이미 로드 중 — 중복 호출 방지
  interstitialLoading = true;
  try {
    loadFullScreenAd({
      options: { adGroupId: INTERSTITIAL_AD_GROUP_ID },
      onEvent: (event) => {
        if (event.type === 'loaded') {
          interstitialLoaded = true;
          interstitialLoading = false;
          showLoadedInterstitial();
        }
      },
      onError: (error) => {
        interstitialLoading = false;
        console.warn('[dajageum] loadFullScreenAd 실패', error);
      },
    });
  } catch (error) {
    interstitialLoading = false;
  }
}

// ===== 공유하기 =====
// 토스 앱 안에서는 Share.createLink(intoss://dajageum) → Share.sendMessage(네이티브 공유 시트),
// 일반 브라우저(로컬 확인용)에서는 navigator.share → 클립보드 복사 순으로 대체한다.
const SHARE_DEEP_LINK = 'intoss://dajageum';
const SHARE_FALLBACK_URL = 'https://tossminiapp.com/s/JDk27sv5';

export type ShareResult = 'shared' | 'copied' | 'failed';

function inTossWebView(): boolean {
  return typeof window !== 'undefined' && (window as unknown as { ReactNativeWebView?: unknown }).ReactNativeWebView != null;
}

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* 아래 execCommand 로 재시도 */
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-1000px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  } catch {
    return false;
  }
}

async function tossShare(message: string): Promise<boolean> {
  if (!inTossWebView()) return false;
  try {
    const link = await Share.createLink({ path: SHARE_DEEP_LINK });
    if (!link) return false;
    await Share.sendMessage({ message: `${message}\n${link}` });
    return true;
  } catch (error) {
    console.warn('[dajageum] 토스 공유 실패', error);
    return false;
  }
}

async function webShare(message: string, title?: string): Promise<boolean> {
  if (typeof navigator === 'undefined' || typeof navigator.share !== 'function') return false;
  try {
    await navigator.share({ title, text: message, url: SHARE_FALLBACK_URL });
    return true;
  } catch (error) {
    // 사용자가 공유 시트를 닫은 경우는 실패로 보지 않는다.
    return (error as Error | undefined)?.name === 'AbortError';
  }
}

/** 메시지를 공유한다. 토스 공유 시트 → 웹 공유 → 클립보드 복사 순으로 시도한다. */
export async function shareMessage(message: string, title?: string): Promise<ShareResult> {
  if (await tossShare(message)) return 'shared';
  if (await webShare(message, title)) return 'shared';
  if (await copyToClipboard(`${message}\n${SHARE_FALLBACK_URL}`)) return 'copied';
  return 'failed';
}

export function destroyBanner(): void {
  try {
    bannerDestroy?.();
  } catch {
    /* noop */
  }
  bannerDestroy = null;
  bannerAttached = false;
  bannerInitStarted = false;
  hideSlot();
}

declare global {
  interface Window {
    DJAds?: {
      initBanner: typeof initBanner;
      showInterstitial: typeof showInterstitial;
      preloadInterstitial: typeof preloadInterstitial;
      destroyBanner: typeof destroyBanner;
    };
    DJShare?: {
      share: typeof shareMessage;
    };
  }
}

window.DJAds = { initBanner, showInterstitial, preloadInterstitial, destroyBanner };
window.DJShare = { share: shareMessage };

// 앱 초기화가 끝난 뒤 배너를 준비하고, 첫 전면 광고를 미리 불러둔다.
window.addEventListener('load', () => {
  window.setTimeout(() => {
    initBanner();
    preloadInterstitial();
  }, 500);
});
