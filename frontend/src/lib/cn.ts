/**
 * 类名拼接工具。
 *
 * 项目里没有引入 clsx / tailwind-merge 之类的依赖，
 * 因为需求简单到不值得多两个包：过滤掉 falsy 值再拼起来即可。
 */

export type ClassValue = string | number | null | undefined | false | ClassValue[]

/** 拼接类名，自动过滤掉 false / null / undefined / 空字符串 */
export function cn(...values: ClassValue[]): string {
  const out: string[] = []

  const walk = (value: ClassValue) => {
    if (!value) {
      return
    }
    if (Array.isArray(value)) {
      value.forEach(walk)
      return
    }
    out.push(String(value))
  }

  values.forEach(walk)
  return out.join(' ')
}
