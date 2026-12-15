import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const m = { status: vi.fn(), enable: vi.fn(), create: vi.fn(), revoke: vi.fn(), audit: vi.fn(), snippets: vi.fn() }
vi.mock('../api', () => ({ api: {
  mcpStatus: (...a: unknown[]) => m.status(...a), mcpEnable: (...a: unknown[]) => m.enable(...a), mcpCreateClient: (...a: unknown[]) => m.create(...a),
  mcpRevoke: (...a: unknown[]) => m.revoke(...a), mcpAudit: (...a: unknown[]) => m.audit(...a), mcpSnippets: (...a: unknown[]) => m.snippets(...a),
} }))
import AgentsCard from './AgentsCard.vue'

const SNIP = { url: 'http://127.0.0.1:8765/mcp', claude_code: { stdio: 'claude mcp add oly -- python', http: 'claude mcp add --transport http oly URL' },
  claude_desktop: { file: 'claude_desktop_config.json', stdio: '{"mcpServers":{}}', http: '{}' }, cursor: { file: '~/.cursor/mcp.json', stdio: '{}', http: '{}' } }
const base = { enabled: true, endpoint: 'http://127.0.0.1:8765/mcp', port: 8765, clients: [], connected: [], tools: 87, resources: 13, prompts: 7, sampling_available: false, presets: {}, scopes: [] }
beforeEach(() => { Object.values(m).forEach((f) => f.mockReset()); m.audit.mockResolvedValue({ items: [] }) })

describe('AgentsCard', () => {
  it('is off by default and only offers the switch', async () => {
    m.status.mockResolvedValue({ ...base, enabled: false })
    const w = mount(AgentsCard); await flushPromises()
    expect(w.find('[data-testid=agents-off]').exists()).toBe(true)
    expect(w.find('[data-testid=agents-create]').exists()).toBe(false)
    expect(m.audit).not.toHaveBeenCalled()
  })
  it('turns agents on through the API', async () => {
    m.status.mockResolvedValue({ ...base, enabled: false }); m.enable.mockResolvedValue(base)
    const w = mount(AgentsCard); await flushPromises()
    await w.get('[data-testid=agents-enable]').setValue(true); await flushPromises()
    expect(m.enable).toHaveBeenCalledWith(true)
  })
  it('creates a client and shows its token and snippets once', async () => {
    m.status.mockResolvedValue(base)
    m.create.mockResolvedValue({ client: { id: 'c1', name: 'Claude Code', scopes: ['read'], created_at: 1, last_used_at: null }, token: 'oly_c1_secret', token_file: 'x', snippets: SNIP })
    const w = mount(AgentsCard); await flushPromises()
    await w.get('[data-testid=agents-name]').setValue('Claude Code')
    await w.get('form').trigger('submit'); await flushPromises()
    expect(m.create).toHaveBeenCalledWith('Claude Code', 'assistant')
    expect(w.get('[data-testid=agents-token]').text()).toContain('oly_c1_secret')
    expect(w.get('[data-testid=agents-snippet]').text()).toContain('claude mcp add oly')
    await w.get('[data-testid=agents-token] button:last-child').trigger('click')  // "done" hides the token for good
    expect(w.find('[data-testid=agents-token]').exists()).toBe(false)
  })
  it('lists clients and revokes one after confirmation', async () => {
    m.status.mockResolvedValue({ ...base, clients: [{ id: 'c1', name: 'Cursor', scopes: ['read', 'jobs'], created_at: 1, last_used_at: null }] })
    m.revoke.mockResolvedValue(undefined)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    const w = mount(AgentsCard); await flushPromises()
    expect(w.get('[data-testid=agents-client]').text()).toContain('Cursor')
    await w.get('[data-testid=agents-client] .danger').trigger('click'); expect(m.revoke).not.toHaveBeenCalled()
    await w.get('[data-testid=agents-client] .danger').trigger('click'); await flushPromises()
    expect(m.revoke).toHaveBeenCalledWith('c1'); confirm.mockRestore()
  })
  it('reports a load failure inline', async () => {
    m.status.mockRejectedValue(new Error('x'))
    const w = mount(AgentsCard); await flushPromises()
    expect(w.find('[data-testid=agents-failed]').exists()).toBe(true)
  })
  it('keeps a failing activity log apart from the main load', async () => {
    m.status.mockResolvedValue(base); m.audit.mockRejectedValue(new Error('x'))
    const w = mount(AgentsCard); await flushPromises()
    expect(w.find('[data-testid=agents-failed]').exists()).toBe(false)
    expect(w.find('[data-testid=agents-audit-failed]').exists()).toBe(true)
    expect(w.find('[data-testid=agents-enable]').exists()).toBe(true)
  })
  it('ignores the snippets of a client picked earlier when a newer pick answered first', async () => {
    m.status.mockResolvedValue({ ...base, clients: [{ id: 'a', name: 'A', scopes: ['read'], created_at: 1, last_used_at: null }, { id: 'b', name: 'B', scopes: ['read'], created_at: 1, last_used_at: null }] })
    let resolveA!: (v: unknown) => void
    m.snippets.mockImplementation((id: string) => id === 'a' ? new Promise((r) => { resolveA = r }) : Promise.resolve({ ...SNIP, claude_code: { stdio: 'FOR-B', http: '' } }))
    const w = mount(AgentsCard); await flushPromises()
    const btns = w.findAll('[data-testid=agents-client] button:not(.danger)')
    await btns[0].trigger('click'); await btns[1].trigger('click'); await flushPromises()
    resolveA({ ...SNIP, claude_code: { stdio: 'FOR-A', http: '' } }); await flushPromises()
    expect(w.get('[data-testid=agents-snippet]').text()).toBe('FOR-B')
  })
  it('wires tabs to a tabpanel and moves with the arrow keys', async () => {
    m.status.mockResolvedValue({ ...base, clients: [{ id: 'a', name: 'A', scopes: ['read'], created_at: 1, last_used_at: null }] }); m.snippets.mockResolvedValue(SNIP)
    const w = mount(AgentsCard, { attachTo: document.body }); await flushPromises()
    await w.get('[data-testid=agents-client] button').trigger('click'); await flushPromises()
    const tabs = w.findAll('[role=tab]')
    expect(tabs[0].attributes('aria-controls')).toBe('agt-panel'); expect(tabs[1].attributes('tabindex')).toBe('-1')
    expect(w.get('[role=tabpanel]').attributes('aria-labelledby')).toBe('agt-tab-claude_code')
    await w.get('[role=tablist]').trigger('keydown', { key: 'ArrowRight' })
    expect(tabs[1].attributes('aria-selected')).toBe('true')
    w.unmount()
  })
  it('clears the token and snippets when agents are turned off', async () => {
    m.status.mockResolvedValue(base)
    m.create.mockResolvedValue({ client: { id: 'c1', name: 'X', scopes: ['read'], created_at: 1, last_used_at: null }, token: 'oly_secret', token_file: 'x', snippets: SNIP })
    m.enable.mockResolvedValue({ ...base, enabled: false })
    const w = mount(AgentsCard); await flushPromises()
    await w.get('[data-testid=agents-name]').setValue('X'); await w.get('form').trigger('submit'); await flushPromises()
    m.status.mockResolvedValue({ ...base, enabled: false })
    await w.get('[data-testid=agents-enable]').setValue(false); await flushPromises()
    m.status.mockResolvedValue(base); m.enable.mockResolvedValue(base)
    await w.get('[data-testid=agents-enable]').setValue(true); await flushPromises()
    expect(w.find('[data-testid=agents-token]').exists()).toBe(false)
    expect(w.find('[data-testid=agents-snippets]').exists()).toBe(false)
  })
})
