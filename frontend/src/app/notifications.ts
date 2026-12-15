export const noticeEvent = "englishwords:notice";

export function notify(message: string) {
  window.dispatchEvent(new CustomEvent(noticeEvent, { detail: message }));
}
