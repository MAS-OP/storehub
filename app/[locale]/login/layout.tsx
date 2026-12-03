import LocaleSwitcher from '@/components/admin/LocaleSwitcher'

type Props = {
  children: React.ReactNode
  params: Promise<{ locale: string }>
}

export default async function LoginLayout({ children, params }: Props) {
  const { locale } = await params
  return (
    <>
      <LocaleSwitcher locale={locale} variant="floating" />
      {children}
    </>
  )
}
