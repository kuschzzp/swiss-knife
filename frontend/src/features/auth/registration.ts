/** 注册表单的即时校验，保持与后端密码约束一致；服务端仍是最终校验边界。 */
export interface RegistrationFieldError {
  field: 'password' | 'confirmation'
  message: string
}

/** 确认密码按原始字符串比较，不自动去掉空格或改写用户输入。 */
export function validateRegistrationPassword(
  password: string,
  confirmation: string,
): RegistrationFieldError | null {
  if (password.length < 8 || password.length > 256) {
    return { field: 'password', message: '请设置 8 至 256 个字符的密码。' }
  }
  if (/^\p{Decimal_Number}+$/u.test(password)) {
    return { field: 'password', message: '密码不能全为数字。' }
  }
  if (!confirmation) return { field: 'confirmation', message: '请再次输入密码。' }
  if (password !== confirmation) {
    return { field: 'confirmation', message: '两次输入的密码不一致。' }
  }
  return null
}
