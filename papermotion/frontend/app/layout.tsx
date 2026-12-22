import type {Metadata} from 'next';
import './style.css';
import 'katex/dist/katex.min.css';
export const metadata:Metadata={title:'PaperMotion EDIT · Research teaser studio',description:'Turn your research paper into a grounded animated teaser.'};
export default function Layout({children}:{children:React.ReactNode}){
  return <html lang="en"><body>{children}</body></html>;
}
