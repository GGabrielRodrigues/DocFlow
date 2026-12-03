import { expect, test } from "@playwright/test"
import { installFakeDocflowApi } from "./fake-api-server"

test.describe("FE-17: Fluxo principal ponta a ponta do DocFlow", () => {
  test("cadastro → upload → transcrição → geração → validação → exportação", async ({
    page,
  }) => {
    await installFakeDocflowApi(page)

    // 1. Cadastro de instituição e primeiro administrador
    await page.goto("/")
    await page.getByRole("button", { name: /cadastrar instituição/i }).click()

    await page
      .getByLabel(/nome da instituição/i)
      .fill("Escola Estadual Horizonte")
    await page.getByLabel(/cnpj/i).fill("11.222.333/0001-81")
    await page.getByLabel(/nome completo/i).fill("Marina Silva")
    await page.getByLabel(/e-mail/i).fill("marina@horizonte.edu.br")
    await page.getByLabel(/^senha$/i).fill("SenhaForte123!")
    await page.getByRole("button", { name: /criar conta|cadastrar/i }).click()

    await expect(
      page.getByText(/escola estadual horizonte/i).first(),
    ).toBeVisible()

    // 2. Upload de mídia
    await page.getByRole("button", { name: /mídias/i }).click()
    await page.getByRole("button", { name: /enviar mídia/i }).click()

    const fileInput = page.locator('input[type="file"]')
    await fileInput.setInputFiles({
      name: "reuniao-pedagogica.mp4",
      mimeType: "video/mp4",
      buffer: Buffer.from("fake-mp4-content-for-e2e"),
    })
    await page
      .getByRole("button", { name: /iniciar envio|enviar arquivo/i })
      .click()

    await expect(page.getByText(/reuniao-pedagogica/i).first()).toBeVisible()

    // 3. Solicitar transcrição
    await page.getByRole("button", { name: /transcrições/i }).click()
    await page.getByRole("button", { name: /solicitar transcrição/i }).click()
    await page
      .getByRole("button", {
        name: /confirmar solicitação|iniciar transcrição/i,
      })
      .click()

    await expect(page.getByText(/reuniao-pedagogica/i).first()).toBeVisible()

    // 4. Assistente de geração de documento (FE-12)
    await page.getByRole("button", { name: /documentos/i }).click()
    await page.getByRole("button", { name: /novo documento/i }).click()

    await page
      .getByRole("button", { name: /continuar para transcrições/i })
      .click()
    await page
      .getByRole("button", { name: /continuar para informações extras/i })
      .click()
    await page
      .getByLabel(/informações extras para a geração/i)
      .fill("Local: Sala da diretoria.")
    await page.getByRole("button", { name: /gerar documento com ia/i }).click()

    await expect(
      page.getByRole("heading", {
        name: /passo 4: revisão de campos e evidências/i,
      }),
    ).toBeVisible()

    // Completa campo obrigatório pendente e envia para validação
    await page.getByLabel(/valor do campo data da reunião/i).fill("22/05/2026")
    await page.getByRole("button", { name: /salvar campo/i }).click()
    await expect(page.getByText(/campo requer atenção/i)).toHaveCount(0)

    await page.getByRole("button", { name: /enviar para validação/i }).click()

    // 5. Validação e Exportação PDF (FE-14)
    await page.getByRole("button", { name: /validações/i }).click()
    await expect(
      page.getByText(/ata de reunião — reunião pedagógica/i),
    ).toBeVisible()

    await page.getByRole("button", { name: /exportar pdf/i }).click()
    await expect(page.getByText(/exportação concluída/i)).toBeVisible()

    await page.getByRole("button", { name: /^aprovar$/i }).click()
    await expect(
      page.getByText(/documento aprovado com sucesso/i),
    ).toBeVisible()
  })
})
