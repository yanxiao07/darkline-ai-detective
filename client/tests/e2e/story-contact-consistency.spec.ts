import { expect, test } from '@playwright/test'

for (const [caseId, name, reason] of [
  ['test_conspiracy_contact', '陆文远', '已故'],
  ['test_missing_contact', '苏婉清', '无法联系'],
]) {
  test(`${name} remains in the correct case address book with story-consistent contact status`, async ({ page, request }) => {
    const { investigation_id: id } = await (await request.post(`/api/cases/${caseId}/investigate`)).json()
    const projected = await (await request.get(`/api/cases/${caseId}?investigation_id=${id}`)).json()
    expect(projected.characters).toHaveLength(3)
    expect(projected.characters[0].name).toBe(name)
    expect(projected.characters[0].can_chat).toBe(false)
    await page.addInitScript(() => sessionStorage.setItem('tutorial_dismissed', '1'))
    await page.goto(`/case/${caseId}?investigation=${id}`)
    await page.getByRole('button', { name: '继续调查', exact: true }).click()
    await page.locator('.dt-site-tile').filter({ hasText: '微信' }).click()
    await page.getByRole('button', { name: '通讯录', exact: true }).click()
    const addressBook = page.getByRole('complementary', { name: '微信通讯录', exact: true })
    await expect(addressBook.locator('.wc-contact')).toHaveCount(3)
    await addressBook.getByRole('button', { name: `查看${name}资料`, exact: true }).click()
    const contact = page.getByRole('region', { name: `${name}的调查对话`, exact: true })
    await expect(contact).toContainText(reason)
    await expect(contact.getByRole('textbox')).toHaveCount(0)
    const denied = await request.post(`/api/investigations/${id}/conversations/${projected.characters[0].id}`, {
      data: { request_id: 'must-not-revive', message: '你好', clue_ids: [] },
    })
    expect(denied.status()).toBe(409)
    expect((await denied.json()).detail).toContain(reason)
    expect((await (await request.get(`/api/investigations/${id}/conversations/${projected.characters[0].id}`)).json()).turns).toEqual([])
  })
}
