/**
 * 文件保存位置选择与流式落盘。
 *
 * 为什么需要这个模块（见 `docs/开发文档.md` 第四部分第 11 条）：
 *
 * 服务端下载好的文件存在 `downloads/<job_id>/`，用户要拿到本地副本。
 * 早期实现是任务完成后往页面注入隐藏 iframe 指向文件接口，结果是浏览器
 * 又完整拉取一遍，用户看到「下载了两次」，而且落点永远是浏览器默认目录。
 *
 * 现在改为 File System Access API：
 *   1. 用户在点击「下载并保存到…」时弹出系统原生对话框（选择文件夹与文件名）
 *   2. 拿到 FileSystemFileHandle 后开始服务端下载
 *   3. 下载完成后把响应体流式写入该句柄，文件直接落到用户选定的位置
 *
 * 浏览器限制：`showSaveFilePicker()` 强制要求「瞬时用户激活」（transient
 * activation），也就是必须由点击等手势直接触发。下载耗时数分钟后才调用
 * 一定会抛 SecurityError，因此**只能先选位置、后写文件**，不能等下载结束
 * 再弹对话框。这不是实现取舍，是平台的硬性约束。
 *
 * 可用性：该 API 还要求安全上下文。`127.0.0.1` 与 `localhost` 视为安全，
 * 因此本机自用部署可用；若以局域网 IP（如 http://192.168.x.x）访问则不可用，
 * 此时由调用方降级为普通下载。
 */

/** TS 的 lib.dom 尚未收录 File System Access API 的入口方法，按规范补声明。 */
declare global {
  interface Window {
    showSaveFilePicker?: (options?: SaveFilePickerOptions) => Promise<FileSystemFileHandle>
  }
}

interface SaveFilePickerOptions {
  suggestedName?: string
  types?: FilePickerAcceptType[]
}

interface FilePickerAcceptType {
  description?: string
  accept: Record<string, string[]>
}

/** 写入进度回调：已写入字节数与总字节数（总量未知时为 null） */
export type SaveProgressHandler = (written: number, total: number | null) => void

/** 本机环境是否支持让用户选择保存位置。 */
export function canPickSaveLocation(): boolean {
  return typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function'
}

/**
 * 弹出系统保存对话框，返回用户选定的文件句柄。
 *
 * **必须在点击事件处理器里直接调用**，中间不能有 await 隔断，否则会因
 * 缺少用户手势而抛 SecurityError。
 *
 * @returns 句柄；用户取消对话框时返回 null。
 */
export async function pickSaveLocation(
  suggestedName: string,
  accept?: FilePickerAcceptType['accept'],
): Promise<FileSystemFileHandle | null> {
  if (typeof window.showSaveFilePicker !== 'function') {
    throw new Error('当前浏览器不支持选择保存位置')
  }
  try {
    return await window.showSaveFilePicker({
      suggestedName,
      types: accept ? [{ description: '视频文件', accept }] : undefined,
    })
  } catch (error) {
    // 用户点了取消：不是错误，按「什么也不做」处理
    if (error instanceof DOMException && error.name === 'AbortError') {
      return null
    }
    throw error
  }
}

/**
 * 把服务端文件流式写入用户选定的句柄。
 *
 * 用流式读取而不是 `blob()`，避免大文件整块进内存。
 *
 * @returns 实际写入的字节数。
 */
export async function saveUrlToHandle(
  url: string,
  handle: FileSystemFileHandle,
  onProgress?: SaveProgressHandler,
): Promise<number> {
  const response = await fetch(url)
  if (!response.ok) {
    throw new Error(`读取文件失败（HTTP ${response.status}）`)
  }

  const lengthHeader = response.headers.get('content-length')
  const total = lengthHeader ? Number(lengthHeader) : null
  const writable = await handle.createWritable()

  let written = 0
  try {
    const reader = response.body?.getReader()
    if (!reader) {
      // 极少数环境没有可读流，退回整块写入
      const blob = await response.blob()
      await writable.write(blob)
      written = blob.size
      onProgress?.(written, total)
    } else {
      for (;;) {
        const { done, value } = await reader.read()
        if (done) {
          break
        }
        if (value) {
          await writable.write(value)
          written += value.byteLength
          onProgress?.(written, total)
        }
      }
    }
    await writable.close()
  } catch (error) {
    // 中断时丢弃半成品，不留下损坏的文件
    await writable.abort().catch(() => undefined)
    throw error
  }

  return written
}

/**
 * 降级方案：用 `<a download>` 触发一次浏览器下载。
 *
 * 用于不支持文件选择 API 的环境（如局域网 IP 访问），
 * 或用户明确要求存到浏览器默认下载目录。
 */
export function downloadViaAnchor(url: string, filename?: string): void {
  const anchor = document.createElement('a')
  anchor.href = url
  if (filename) {
    anchor.download = filename
  }
  anchor.rel = 'noopener'
  anchor.style.display = 'none'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}

/** 去掉文件名里系统不允许的字符，并限制长度。 */
export function safeFileName(value: string, fallback = 'video'): string {
  const cleaned = value.replace(/[/\\:*?"<>|\u0000-\u001f]/g, '_').trim()
  return cleaned.slice(0, 120) || fallback
}
