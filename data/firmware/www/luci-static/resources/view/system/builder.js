'use strict';
'require view';
'require fs';
'require ui';
'require rpc';
'require poll';

const dir = '/tmp/builder-private/';
async function call(op, data) {
	const args = [op];
	if (data) args.push(Array.from(new TextEncoder().encode(JSON.stringify(data)),
		x => x.toString(16).padStart(2, '0')).join(''));
	const reply = await fs.exec('/usr/libexec/builder', args);
	if (reply.code) throw Error('无法执行固件管理程序，请检查系统日志。');
	const result = JSON.parse(reply.stdout);
	if (result.error) throw Error(result.error);
	return result;
}

function button(label, fn, style = 'apply') {
	const btn = E('button', { 'type': 'button', 'class': 'btn cbi-button cbi-button-' + style }, label);
	btn.onclick = async () => {
		btn.disabled = true;
		try {
			const result = await fn(btn);
			if (result && result.message) ui.addNotification(null, E('p', {}, result.message), 'info');
		} catch (e) { ui.addNotification(null, E('p', {}, e.message), 'error'); }
		finally { btn.disabled = false; }
	};
	return btn;
}
function box(title, items) {
	return E('section', { 'class': 'cbi-section' }, [E('h3', {}, title), ...items]);
}
function choices(rows, existing) {
	const groups = [], summary = E('p');
	function selected() {
		return groups.flatMap(g => g.files.filter(f=>f.input.checked));
	}
	function update() {
		summary.textContent = '已选 ' + selected().length + ' 个文件';
	}
	const grid = E('div', { 'style': 'display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,255px),1fr));gap:.6em' });
	rows.forEach(row => {
		const all = E('input', {type:'checkbox'});
		all.checked = row.selected;
		const files = row.files.map((path,i)=>{
			const input = E('input', {type:'checkbox'});
			input.checked = row.selected;
			input.onchange = () => {
				all.checked = files.every(f=>f.input.checked);
				all.indeterminate = !all.checked && files.some(f=>f.input.checked);
				update();
			};
			return {path,input,token:row.tokens[i]};
		});
		all.onchange = () => { files.forEach(f=>{f.input.checked=all.checked;}); update(); };
		groups.push({all,files,row});
		const title = row.label + (row.manual ? ' · 单独确认' : row.changed && !existing ? ' · 与 /rom 不同' : '');
		grid.appendChild(E('div', { style: 'border:1px solid #8996a644;padding:.75em;border-radius:6px;overflow-wrap:anywhere' }, [
			E('label', {}, [all, ' ', title]),
			E('details', {}, [E('summary', {style:'cursor:pointer'}, row.files.length + ' 个文件'),
				...files.map(f => E('div', {}, [E('label',{},[f.input, ' ', (existing ? (existing.includes(f.path) ? '覆盖 ' : '新增 ') : '') + '/' + f.path])]))])
		]));
	});
	update();
	return { node: E('div', {}, [summary,grid]), paths:()=>selected().map(f=>f.path), ids: () => {
		const ids = groups.flatMap(g=>g.all.checked && !existing ? [g.row.id] :
			g.files.filter(f=>f.input.checked).map(f=>f.token));
		if (!ids.length) throw Error('请至少选择一个文件。');
		return ids;
	} };
}
function backup(state) {
	const list = choices(state.groups);
	const preview = E('div');
	const download = button('下载所选配置', async () => {
		const ids = list.ids();
		await call('export', {ids});
		const form = E('form', { method:'post', action:L.env.cgi_base + '/cgi-download' });
		const args = { sessionid:rpc.getSessionID(), path:dir+'backup.tar.gz',
			filename:'builder-' + new Date().toISOString().slice(0,10) + '.tar.gz' };
		for (const name in args) form.appendChild(E('input',{type:'hidden',name,value:args[name]}));
		document.body.appendChild(form);
		form.submit();
		form.remove();
	});
	const upload = button('上传并预览备份', async btn => {
		preview.replaceChildren();
		await ui.uploadFile(dir+'restore.tar.gz',btn);
		const r = await call('preview');
		const pick = choices(r.groups,r.existing);
		const apply = button('确认恢复所选文件', async () => {
			const ids = pick.ids();
			const paths = pick.paths();
			const count = paths.filter(p=>r.existing.includes(p)).length;
			if (!window.confirm('即将覆盖 '+count+' 个文件，新增 '+(paths.length-count)+' 个文件。请先备份当前配置并停止相关服务。\n\n'+paths.join('\n'))) return;
			const result = await call('restore',{ids,key:r.key});
			preview.replaceChildren();
			return result;
		},'negative');
		preview.appendChild(box('选择要恢复的内容', [
			E('p', {}, r.verified ? '文件与包内清单一致。只恢复你信任的备份。' : '旧版备份没有校验清单，只显示白名单内的文件。'),
			E('p', {}, r.skipped.length ? '检测到未合并的数据库日志，已跳过 '+r.skipped.join('、') : ''),
			E('p', {}, '身份密钥仅建议恢复到原设备。网络和防火墙配置可能改变管理地址或导致断连。'),
			pick.node, E('p', {}, [apply])
		]));
	});
	return E('div', {}, [
		box('按需恢复', [
			E('p', {}, '上传本页导出的文件或标准 OpenWrt tar.gz 备份。预览不会写入系统配置。'),
			upload, ' ', button('清理临时文件', async () => { preview.replaceChildren(); return call('clear'); },'neutral'),
			preview
		]),
		box('选择备份内容', [
			E('p', {}, '预选启用或与 /rom 有差异的部分插件配置及订阅。/rom 可能是旧系统，勾选前请核对路径。系统密码、挂载表、核心、日志和缓存不在范围内。'),
			E('p', {}, '备份可能包含密钥和订阅，文件未加密。只在可信网络操作，下载后请清理临时文件。青龙请先停容器。'),
			download, list.node, E('p',{},[button('下载所选配置',()=>download.click())])
		])
	]);
}
function settings(state) {
	const fields = {};
	function field(name, text, options) {
		const input = fields[name] = options ? E('select',{},Object.entries(options).map(([v,t])=>E('option',{value:v},t))) :
			E('input',{type:['port','bootstrap','retry'].includes(name)?'text':'checkbox'});
		if (input.type === 'checkbox') input.checked = state.settings[name] === '1';
		else input.value = state.settings[name] || (name === 'port' ? '6053' : options ? 'original' : '');
		return E('div',{'class':'cbi-value'},[E('label',{'class':'cbi-value-title'},text), E('div',{'class':'cbi-value-field'},[input])]);
	}
	function preset(enhanced) {
		fields.ua.checked = true;
		fields.dns.value = enhanced ? 'smartdns' : 'original';
		for (const name of ['play','zerotier','geoip']) fields[name].checked = enhanced;
	}
	return box('OpenClash 优化', [
		E('p', {}, '通用模式只补充缺失的下载 UA。增强模式另启用 SmartDNS 和三条分流规则。预设保留手填的域名列表，保存后请在 OpenClash 中重新应用配置。'),
		button('通用',()=>preset(false),'neutral'),' ',button('增强',()=>preset(true),'neutral'),
		field('ua','补充缺失的 Provider UA'),
		field('dns','DNS 解析方式',{original:'沿用 OpenClash',smartdns:'跟随 SmartDNS 端口',local:'指定本机端口'}),
		field('port','指定本机 DNS 端口'),
		E('p',{},'本机 DNS 必须能应答，代理组名称需以「 手动选择」结尾且不能回退到 DIRECT。条件不符时沿用原 DNS。'),
		field('play','Google Play 国内 IP 直连'), field('zerotier','UDP 9993 直连'),
		field('geoip','允许 GEOIP 国内直连规则解析域名'),
		field('bootstrap','优先本地解析的域名（空格分隔）'),
		field('retry','解除强制直连的 Provider 域名（空格分隔）'),
		button('保存设置',()=>{
			const values = {};
			for(const [name,field] of Object.entries(fields))
				values[name] = field.type === 'checkbox' ? (field.checked?'1':'0') : field.value.trim();
			return call('settings',{values});
		})
	]);
}
function acceleration(state, pane) {
	const live = E('div', {}, '读取网络状态…');
	const fields = {}, holder = E('div'), controls = E('div');
	let current, busy = false;
	const labels = {
		flow_offloading: '软件流量卸载',
		flow_offloading_hw: '请求硬件卸载',
		fullcone: 'IPv4 全锥形 NAT',
		fullcone6: 'IPv6 全锥形 NAT'
	};
	function row(label, input) {
		return E('div', { 'class':'cbi-value' }, [
			E('label', { 'class':'cbi-value-title', 'for':input.id }, label),
			E('div', { 'class':'cbi-value-field' }, [input])
		]);
	}
	function show(s) {
		const metric = (name, value) => E('div', { 'class':'tr' }, [
			E('div', { 'class':'td left' }, name), E('div', { 'class':'td right' }, value)
		]);
		const count = n => n == null ? '无法读取连接表' : n ? n+' 条连接' : '本次未检测到';
		const rule = k => s.rules == null ? '无法读取' : s.rules[k] ? '已有规则' : '未检测到规则';
		const rows = [
			metric('软件卸载', count(s.counts[0])), metric('硬件卸载', count(s.counts[1])),
			metric('fw4 流量卸载',rule('flow')), metric('FullCone IPv4 / IPv6',rule('ipv4')+' / '+rule('ipv6')),
			metric('当前 TCP 算法',s.active.toUpperCase()),
			metric('已加载模块',s.modules.join(' · ') || '未检测到')
		];
		live.replaceChildren(E('div',{'class':'table'},rows),
			E('p',{},'采样于 '+new Date().toLocaleTimeString()+'。打开硬件卸载开关后，仍需设备和驱动支持。'));
		if (s.qos.length) live.appendChild(E('p',{'class':'alert-message warning'},
			s.qos.join('、')+' 已启用。流量卸载可能影响限速和统计，建议先关闭卸载再对比。'));
		if (current && current.key !== s.key)
			live.appendChild(E('p',{'class':'alert-message warning'},'设置已在其他位置更改，请重新读取后再应用。'));
	}
	function edit(s) {
		current = s;
		const rows = [];
		for (const [k,label] of Object.entries(labels)) {
			const f = fields[k] = E('input',{id:'acc-'+k,type:'checkbox'});
			f.defaultChecked = f.checked = ['1','on','yes','true','2'].includes(s.firewall[k]);
			rows.push(row(label+(s.firewall[k]==='2'?'（现用 NAT1）':''),f));
		}
		const sw = fields.flow_offloading, hw = fields.flow_offloading_hw;
		sw.onchange = () => { if (!sw.checked) hw.checked = false; };
		hw.onchange = () => { if (hw.checked) sw.checked = true; };
		const tcp = fields.tcp = E('select',{id:'acc-tcp'},[
			E('option',{value:'default'},'跟随系统'),
			...['cubic','bbr'].filter(v=>s.available.includes(v)||s.tcp===v)
				.map(v=>E('option',{value:v},v.toUpperCase()))
		]);
		tcp.value = s.tcp;
		rows.push(row('本机新建 TCP 连接',tcp));
		if (!s.available.includes('bbr')) rows.push(E('p',{},'当前内核没有提供 BBR。'));
		holder.replaceChildren(...rows);
		controls.replaceChildren(button('应用更改',()=>save(false)),
			button('重新读取',()=>refresh(true),'neutral'));
		if (s.undo) controls.appendChild(button('恢复上次应用前的设置',()=>save(true),'neutral'));
	}
	async function refresh(reset) {
		if (busy) return;
		busy = true;
		try {
			const s = await call('network');
			if (reset || !current) edit(s);
			show(s);
		} catch(e) { live.textContent = e.message; }
		finally { busy = false; }
	}
	async function save(undo) {
		if (busy) return;
		const values = {};
		for (const k of Object.keys(labels))
			if (fields[k].checked !== fields[k].defaultChecked) values[k] = fields[k].checked ? '1' : '0';
		if (fields.tcp.value !== current.tcp) values.tcp = fields.tcp.value;
		if (!undo && !Object.keys(values).length) return {message:'没有需要应用的更改。'};
		if (!window.confirm((undo?'恢复上次应用前的网络加速设置？':'应用所选更改？')+' 防火墙重载时，部分连接可能短暂中断。')) return;
		busy = true;
		try { return await call(undo?'network-undo':'network-apply',{key:current.key,values}); }
		finally { busy = false; await refresh(true); }
	}
	const section = box('网络加速', [live,holder,
		E('p',{},'IPv6 全锥形 NAT 需要防火墙区域启用 IPv6 地址伪装。TCP 选择只影响路由器本机的新连接。这里不会调整 DNS 或代理。'),
		controls]);
	pane.addEventListener('cbi-tab-active', () => refresh(false));
	poll.add(() => {
		if (!section.getClientRects().length || document.hidden) return;
		return refresh(false);
	},15);
	return section;
}
function storage(state) {
	const d = state.disk;
	const nodes = [E('p',{},d.message)];
	if (d.node) nodes.push(E('p',{},d.node+' · '+d.type.toUpperCase()+' · 起点 '+d.start+' 扇区，已 4K 对齐 · '+
		(d.size/2048).toFixed(1)+' → '+(d.target/2048).toFixed(1)+' MiB'));
	if (state.last) nodes.push(E('p',{},'上次执行结果　'+state.last));
	nodes.push(E('p',{},'只扩大原始 ext4 第二分区，保留起点。已有第三分区、独立挂载、SquashFS 等布局会跳过。请先将数据备份到其他设备，确保盘尾没有需要找回的旧分区。'));
	if (state.queued) nodes.push(E('p',{},'已安排下次启动时执行。'),button('取消扩容',async()=>{await call('cancel');location.reload();},'neutral'));
	else if (d.key && d.target>d.size) nodes.push(button('下次启动时扩容',async()=>{
		if(!window.confirm('确认已备份，允许在下次启动时扩展 '+d.node+' 至磁盘尾部？执行中请勿断电。')) return;
		await call('schedule',{key:d.key}); location.reload();
	},'negative'));
	return box('系统分区',nodes);
}
return view.extend({
	load() { return call('status'); },
	render(state) {
		const tabs = [['backup','备份与恢复',backup],['settings','OpenClash',settings],['acceleration','网络加速',acceleration],['storage','存储与扩容',storage],['terminal','终端',s=>box('SSH 登录终端', [E('p',{},'当前 root 登录终端为 '+s.shell+'。更改从下次 SSH 登录开始生效。'), ...['/bin/ash','/usr/bin/zsh'].map(shell=>button('切换到 '+shell,()=>window.confirm('更改 root 登录终端为 '+shell+'？') ? call('shell',{shell}):null,'neutral'))])]];
		const panes = tabs.map(([id,title,render])=>{
			const pane = E('div',{'data-tab':id,'data-tab-title':title});
			pane.appendChild(render(state,pane));
			return pane;
		});
		const panel = E('div',{},panes);
		const root = E('div',{},[E('h2',{},'固件设置'),panel]);
		ui.tabs.initTabGroup(panel.childNodes);
		return root;
	},
	handleSaveApply:null,handleSave:null,handleReset:null
});
