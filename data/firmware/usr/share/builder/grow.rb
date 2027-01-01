# Only extend an existing, aligned ext4 root. Never create, move or format partitions.
require 'json'
require 'digest/sha2'

module Grow
  extend self
  STATE = '/etc/builder-grow.state'
  REQUEST = '/etc/builder-grow.once'
  BACKUP = '/etc/builder-partition-table.txt'
  def read(file)
    File.read(file).strip
  end

  def command(*args)
    out = IO.popen(args, err: File::NULL, &:read)
    raise '读取分区表失败' unless $?.success?
    out
  end

  def table(disk)
    JSON.parse(command('sfdisk','--json',disk)).fetch('partitiontable')
  end

  def plan(t, sectors, node)
    raise '仅支持 512 字节逻辑扇区' unless t['sectorsize'] == 512 && t['unit'] == 'sectors'
    type = t['label']
    raise '无法识别磁盘布局' unless %w[dos gpt].include?(type) && sectors < 2**32
    prefix = node.delete_suffix('2')
    entries = t.fetch('partitions')
    parts = entries.to_h { |p| [p['node'], p] }
    expected = [prefix+'1',node]
    if type == 'gpt' && parts.key?(prefix+'128')
      bios = parts[prefix+'128']
      raise '无法确认 BIOS 引导分区' unless bios['type'].upcase == '21686148-6449-6E6F-744E-656564454649'
      expected << prefix+'128'
    end
    raise '有额外分区或缺少启动分区，保留原布局' unless parts.keys.sort == expected.sort && entries.length == expected.length
    root = parts.fetch(node)
    raise '根分区类型不符' unless %w[83 0FC63DAF-8483-4772-8E79-3D69D8477DE4].include?(root['type'].upcase)
    start = root['start']
    raise '起点未对齐，不能在线移动' unless start.positive? && (start % 8).zero?
    last = 0
    entries.sort_by { |p| p['start'] }.each do |p|
      raise '分区重叠或顺序异常' unless p['start'] >= last && p['start'] <= start && p['size'].positive?
      last = p['start'] + p['size']
    end
    # Reserve GPT backup header and partition array. Round down to a 1 MiB boundary.
    limit = (sectors - (type == 'gpt' ? 34 : 0)) / 2048 * 2048
    raise '分区越界' if last > sectors
    target = [limit - start, root['size']].max
    { node: node, disk: t['device'], type: type, start: start, size: root['size'], target: target,
      key: Digest::SHA256.hexdigest(JSON.generate([t,sectors])) }
  end

  def inspect_root
    mounts = File.readlines('/proc/self/mountinfo').map(&:split)
    roots = mounts.select { |m| m[4] == '/' }
    raise '检测到独立根挂载或外置系统' unless roots.length == 1
    m = roots.first
    raise '仅支持可写 ext4 根分区' unless m[m.index('-')+1] == 'ext4' && m[5].split(',').include?('rw') && m[3] == '/'
    path = File.realpath('/sys/dev/block/'+m[2])
    node = '/dev/' + File.basename(path)
    raise "当前根目录是 #{node}，只支持原始 p2，保留已有分区" unless read(path+'/partition') == '2'
    raise '已有独立系统或恢复挂载' if mounts.any? { |row| %w[/rom /overlay].include?(row[4]) }
    parent = File.dirname(path)
    disk = '/dev/' + File.basename(parent)
    raise '不支持此设备' unless disk.match?(%r{\A/dev/(mmcblk\d+|nvme\d+n\d+|sd[a-z]+)\z}) &&
      [disk+'2',disk+'p2'].include?(node) && File.blockdev?(disk) && File.blockdev?(node)
    raise '扇区或只读状态不支持' unless read(parent+'/queue/logical_block_size') == '512' &&
      read(parent+'/queue/physical_block_size').to_i <= 4096 && read(parent+'/ro') == '0'
    t = table(disk)
    raise '分区表与内核不一致' unless t['device'] == disk &&
      Dir.glob(parent+'/*/partition').map { |p| File.basename(File.dirname(p)) }.sort ==
      t['partitions'].map { |p| File.basename(p['node']) }.sort
    sectors = Integer(read(parent+'/size'))
    p = plan(t,sectors,node)
    raise '分区起点或容量不一致，请重启再检查' unless p[:start] == Integer(read(path+'/start')) &&
      p[:size] == Integer(read(path+'/size'))
    raise '检测到其他挂载方案' if File.file?('/etc/config/fstab') && File.readlines('/etc/config/fstab').any? { |line| line.match?(%r{^\s*option\s+target\s+['"]?/(overlay)?['"]?\s*$}) }
    p
  end

  def change(disk, size, dry)
    args = %w[sfdisk --no-reread --no-tell-kernel --wipe never --wipe-partitions never -N 2]
    args << '--no-act' if dry
    IO.popen(args+[disk], 'w', out: File::NULL) { |io| io.puts ",#{size}" }
    raise '分区修改未完成，请核对分区表' unless $?.success?
  end

  def run
    return unless File.file?(REQUEST)
    intent = read(REQUEST)
    File.unlink(REQUEST)
    system('sync')
    if intent == 'first-boot' && %w[/sysupgrade.tgz /tmp/sysupgrade.tar].any? { |f| File.exist?(f) }
      raise '检测到保留配置升级，跳过自动扩容'
    end
    p = inspect_root
    disk, node = p.values_at(:disk,:node)
    identity = Digest::SHA256.hexdigest([table(disk)['id'],node,p[:start],p[:target]].join(':'))
    if intent == 'finish:'+identity && p[:size] == p[:target]
      return resize(node)
    end
    raise '磁盘布局已变化' unless intent == p[:key] || intent == 'first-boot'
    raise '已无可扩展空间' unless p[:target] > p[:size]
    before = table(disk)
    raise '分区表已变化' unless inspect_root == p
    if p[:type] == 'gpt' && before['lastlba'].to_i < p[:start]+p[:target]-1
      disk_size = Integer(read('/sys/class/block/'+File.basename(disk)+'/size'))
      raise '盘尾已有 GPT 信息，请核实原有数据' if File.binread(disk,8,(disk_size-1)*512) == 'EFI PART'
    end
    change(disk,p[:target],true)
    File.write(BACKUP,command('sfdisk','--dump',disk))
    system('sync')
    change(disk,p[:target],false)
    after = table(disk)
    before['partitions'].find { |q| q['node'] == node }['size'] = p[:target]
    raise '写入后分区校验失败，请人工复核' unless before['partitions'] == after['partitions'] &&
      before['id'] == after['id'] && before['label'] == after['label']
    system('partx','-u','-n','2',disk, out: File::NULL)
    if read('/sys/class/block/'+File.basename(node)+'/size').to_i != p[:target]
      File.write(REQUEST,'finish:'+identity)
      return '分区已扩展，请再重启一次以完成文件系统扩容'
    end
    resize(node)
  end

  def resize(node)
    raise '文件系统扩容失败，请检查系统日志' unless system('resize2fs',node,out: File::NULL)
    'ext4 扩容完成'
  end
end
