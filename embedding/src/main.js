import { DatabricksDashboard } from '@databricks/aibi-client'
import './style.css'

const status = document.querySelector('#status')
const access = document.querySelector('#access')
const login = document.querySelector('#login')
const logout = document.querySelector('#logout')
const retry = document.querySelector('#retry')
const scope = document.querySelector('#scope')
const container = document.querySelector('#dashboard')

async function dashboardConfig() {
  const response = await fetch('/api/embed-token', { method: 'POST' })
  if (!response.ok) {
    const { error } = await response.json()
    throw new Error(error)
  }
  return response.json()
}

async function showDashboard() {
  try {
    const response = await fetch('/api/session')
    if (!response.ok) throw new Error('Could not check your session.')
    const { signedIn, tokenScope } = await response.json()

    logout.hidden = !signedIn
    if (!signedIn) {
      status.textContent = new URLSearchParams(location.search).has('login_error')
        ? 'GitHub sign-in did not complete. Please try again.'
        : 'Sign in to view your assigned token’s historical and live swaps.'
      login.hidden = false
      return
    }
    if (!tokenScope) {
      status.textContent = 'This GitHub account has no dashboard access.'
      return
    }

    scope.textContent = `${tokenScope} · Direct USDC pools`
    scope.hidden = false
    status.textContent = 'Loading the dashboard…'
    const config = await dashboardConfig()
    container.hidden = false
    const dashboard = new DatabricksDashboard({
      ...config,
      container,
      getNewToken: async () => (await dashboardConfig()).token,
    })
    await dashboard.initialize()
    access.hidden = true
  } catch (error) {
    container.hidden = true
    status.textContent = error.message || 'The dashboard could not be loaded.'
    retry.hidden = false
  }
}

retry.addEventListener('click', () => location.reload())
showDashboard()
