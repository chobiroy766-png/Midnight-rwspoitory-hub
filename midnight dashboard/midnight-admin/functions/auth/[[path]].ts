import { proxy, type Env } from '../_proxy';

export const onRequest: PagesFunction<Env> = (context) => proxy(context);
