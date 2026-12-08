import { HomeDubWorkbench } from "@/components/home/home-dub-workbench";
import { initPageLingui } from "@/i18n/initLingui";
import { getAllPlugins } from "@/lib/plugins";
import { getAllSkills, getCatalogLayout } from "@/lib/skills";

interface HomePageProps {
  params: Promise<{ lang: string }>;
}

export default async function HomePage({ params }: HomePageProps) {
  await initPageLingui(params);
  const skills = getAllSkills();
  const layout = getCatalogLayout();
  const plugins = getAllPlugins();

  return (
    <main id="main-content" className="relative flex w-full flex-col">
      <HomeDubWorkbench skills={skills} layout={layout} plugins={plugins} />
    </main>
  );
}
