# frozen_string_literal: true
require 'json'
require 'zlib'
require 'digest/sha2'
require 'fileutils'

module Selective
  extend self
  LIMIT = 32 * 1024 * 1024
  # Only these individual UCI packages are eligible. Never import mount or login databases.
  APPS = %w[firmware arpbind ddns ddnsto easytier luci_socat socat openclash smartdns
            watchcat wechatpush zerotier cifs-mount netdata openlist2 vlmcsd frpc frps
            lucky linkease samba4 nfs vsftpd wrtbwmon appfilter snmpd wolplus etherwake
            autoreboot taskplan upnpd ttyd dufs eqos bandix nlbwmon dockerd argon
            passwall passwall2 shadowsocksr nikki mosdns adguardhome qbittorrent
            transmission aria2 minidlna sqm hd-idle rclone udpxy unblockneteasemusic]
  PRIVATE = %w[network wireless dhcp firewall dropbear]
  LABELS = {
    'clash' => 'OpenClash 订阅配置', 'nodes' => 'OpenClash 节点文件',
    'rules' => 'OpenClash 规则文件', 'dns' => 'SmartDNS 自定义规则',
    'easy' => 'EasyTier 配置', 'ssh' => 'SSH 授权公钥', 'host' => 'SSH 主机密钥',
    'zt' => 'ZeroTier 身份和网络', 'list' => 'OpenList 数据库及配置',
    'qlcfg' => '青龙配置及脚本', 'qldb' => '青龙数据库'
  }
  MANUAL = %w[ssh host zt list qlcfg qldb nodes rules]
  def group(path)
    return if path.start_with?('/') || path.match?(/[\x00-\x1f\\]/) ||
              path.split('/', -1).any? { |v| v.empty? || v.start_with?('.') || v == '__pycache__' }
    return if path.match?(/(?:~|\.bak|\.log|\.tmp|\.pyc|-wal|-shm|-journal)\z/i)
    case path
    when %r{\Aetc/config/([a-zA-Z0-9_-]+)\z}
      name = Regexp.last_match(1)
      "uci_#{name}" if (APPS + PRIVATE).include?(name)
    when %r{\Aetc/openclash/config/[^/]+\.ya?ml\z}i then 'clash'
    when %r{\Aetc/openclash/(proxy_provider|providers)/[^/]+\z} then 'nodes'
    when %r{\Aetc/openclash/rule_provider/[^/]+\z} then 'rules'
    when %r{\Aetc/smartdns/(?:[^/]+\.(?:conf|list)|(?:conf\.d|domain-set)/[^/]+)\z} then 'dns'
    when 'etc/easytier/config.toml' then 'easy'
    when 'etc/dropbear/authorized_keys' then 'ssh'
    when %r{\Aetc/dropbear/dropbear_(rsa|ed25519|ecdsa)_host_key\z} then 'host'
    when %r{\Aetc/zerotier/(identity\.(secret|public)|networks\.d/[\da-f]+(?:\.local)?\.conf|moons\.d/[\da-f]+\.moon)\z}i then 'zt'
    when %r{\Aetc/openlist2/(data\.db|config\.json)\z} then 'list'
    when %r{\Aroot/ql/db/[^/]+\.(?:db|sqlite|sqlite3)\z} then 'qldb'
    when %r{\Aroot/ql/config/.+\z} then 'qlcfg'
    end
  end

  def groups(paths, base, importing = false)
    # A freshly flashed ext4 root has no /rom baseline. Treat explicit enabled
    # settings as a suggestion only, never as restore consent.
    enabled = /^\s*option\s+(?:enable|enabled|active|autostart)\s+['"]?(?:1|true|yes|on)['"]?\s*$/
    paths.group_by { |p| group(p) }.reject { |k, _| !k }.map do |k, files|
      uci = k.delete_prefix('uci_')
      manual = MANUAL.include?(k) || PRIVATE.include?(uci) || uci == 'zerotier'
      changed = files.any? do |path|
        rom = File.join(base, 'rom', path)
        current = File.join(base, path)
        File.file?(rom) && File.file?(current) && !FileUtils.compare_file(rom, current)
      end
      active = !importing && k.start_with?('uci_') && File.foreach(File.join(base, files.first),encoding:'UTF-8').any? { |line| line.valid_encoding? && enabled.match?(line) }
      recommended = !manual && (changed || active || %w[clash easy uci_firmware].include?(k))
      { id: k, label: LABELS.fetch(k, uci), files: files.sort, tokens: files.sort.map { |p| Digest::SHA256.hexdigest(p)[0,16] }, manual: manual,
        selected: !importing && recommended, changed: changed }
    end.sort_by { |row| [row[:selected] ? 0 : row[:manual] ? 2 : 1, row[:label]] }
  end

  def paths(base)
    %w[etc/config etc/dropbear etc/openlist2 etc/zerotier etc/smartdns etc/easytier
       etc/openclash/config etc/openclash/proxy_provider etc/openclash/providers
       etc/openclash/rule_provider root/ql/config root/ql/db].flat_map do |dir|
      Dir.glob("#{dir}/**/*", base: base).select do |path|
        file = File.join(base, path)
        group(path) && File.file?(file) && File.realpath(file) == file
      end
    end
  end

  def database?(path)
    path == 'etc/openlist2/data.db' || group(path) == 'qldb'
  end

  def chosen?(path, selected)
    key = group(path)
    key && (selected.include?(key) || selected.include?(Digest::SHA256.hexdigest(path)[0,16]))
  end

  def export(base, selected, temp, output)
    files = paths(base).select { |p| chosen?(p,selected) }
    raise '没有可备份的文件' if files.empty?
    raise '所选文件合计超过 32 MiB' if files.sum { |p| File.size(File.join(base,p)) } > LIMIT
    hashes = {}
    files.each do |path|
      src, dst = [base, temp].map { |dir| File.join(dir, path) }
      FileUtils.mkdir_p(File.dirname(dst))
      raise '仅支持普通数据库文件名' if database?(path) && !File.basename(path).match?(/\A[\w.-]+\z/)
      if database?(path) && File.binread(src,16) == "SQLite format 3\0"
        raise '数据库快照失败，请先停止对应服务' unless system('sqlite3','-readonly',src,'.timeout 3000',".backup #{dst}",out: File::NULL)
      else
        FileUtils.copy_file(src,dst)
      end
      File.chmod(0o600 | (File.stat(src).mode & 0o100), dst)
      hashes[path] = Digest::SHA256.file(dst).hexdigest
    end
    File.write(File.join(temp,'builder.json'),JSON.generate(hashes))
    raise '备份失败' unless system('tar','-czf',output,'-C',temp,'.')
    File.chmod(0o600,output)
    files.length
  end

  # Read standard short-name tar entries only. Never extract an uploaded archive directly.
  def scan(file)
    raise '压缩包超过 32 MiB' if File.size(file) > LIMIT
    files, manifest, total, chosen, count = {}, nil, 0, 0, 0
    journals = []
    Zlib::GzipReader.open(file) do |gz|
      loop do
        h = gz.read(512)
        raise '压缩包不完整' unless h && h.bytesize == 512
        break if h == "\0" * 512
        count += 1
        raise '文件太多' if count > 8192
        checksum = Integer(h[148,8].delete("\0 ").strip,8)
        h[148,8] = ' ' * 8
        raise '归档头校验失败' unless h.bytes.sum == checksum
        size = Integer(h[124,12].delete("\0 "),8)
        total += size
        raise '解压大小异常' if size.negative? || total > 128*1024*1024
        path = h[0,100].split("\0",2).first.to_s.sub(%r{\A\./},'').force_encoding('UTF-8')
        raise '不安全的路径' if !path.valid_encoding? || path.start_with?('/') || path.split('/').include?('..')
        raise '请用标准短文件名 tar.gz' if %w[x g K L].include?(h[156]) || h[345,155].delete("\0") != ''
        journals << path.sub(/-(wal|journal)\z/, '') if size.positive? && path.match?(/-(wal|journal)\z/)
        keep = path == 'builder.json' || group(path)
        raise '不接受链接或特殊文件' if keep && !["\0",'0'].include?(h[156])
        chosen += size if keep
        raise '可恢复数据超过 32 MiB' if chosen > LIMIT
        if keep
          data = gz.read(size)
          raise '归档内容缺失' unless data && data.bytesize == size
          if path == 'builder.json'
            raise '重复清单' if manifest
            manifest = JSON.parse(data)
          else
            raise '重复文件' if files.key?(path)
            mode = Integer(h[100,8].delete("\0 "),8)
            files[path] = [data, group(path) == 'qlcfg' ? mode & 0o100 : 0]
          end
        else
          left = size
          while left.positive?
            chunk = gz.read([left,65536].min)
            raise '归档内容缺失' unless chunk
            left -= chunk.bytesize
          end
        end
        gz.read((-size) % 512)
      end
      tail = gz.read(65537) || ''
      raise '归档尾部异常' if tail.bytesize > 65536 || !tail.delete("\0").empty? || !gz.eof?
    end
    skipped = journals.select { |path| files.key?(path) && database?(path) }
    skipped.each { |path| files.delete(path) }
    raise '没有白名单内的配置文件' if files.empty?
    if manifest && manifest != files.transform_values { |data,_| Digest::SHA256.hexdigest(data) }
      raise '文件清单校验失败'
    end
    [files, !!manifest, skipped]
  end

  def restore(base, files, selected, rollback)
    targets = files.select { |path,_| chosen?(path,selected) }
    raise '未选择文件' if targets.empty?
    targets.each_key do |path|
      raise '路径不在允许范围' unless group(path)
      current = base
      path.split('/').each do |part|
        current = File.join(current, part)
        raise '目标含符号链接' if File.symlink?(current)
      end
      raise '目标不是普通文件' if File.exist?(current) && !File.file?(current)
      if database?(path) && %w[-wal -shm -journal].any? { |s| File.exist?(current+s) }
        raise '存在数据库日志，请先正常停止对应服务并完成数据库检查'
      end
      if database?(path) && Dir.glob('/proc/[0-9]*/fd/*').any? { |f| (File.readlink(f) rescue nil) == current }
        raise '数据库正在使用，请先停止服务'
      end
    end
    changed = []
    begin
      targets.each do |path,(data,mode)|
        dst, old = [base, rollback].map { |dir| File.join(dir,path) }
        FileUtils.mkdir_p(File.dirname(dst), mode: 0o700)
        if File.exist?(dst)
          FileUtils.mkdir_p(File.dirname(old))
          FileUtils.copy_file(dst,old,true)
        end
        tmp = dst + ".builder-#{Process.pid}"
        perm = File.exist?(dst) ? File.stat(dst).mode & 0o777 : 0o600 | mode
        File.open(tmp,'wbx',0o600) do |f|
          f.write(data)
          f.chmod(perm)
          if File.exist?(dst)
            attr = File.stat(dst)
            f.chown(attr.uid,attr.gid) if Process.uid.zero?
          end
          f.fsync
        end
        File.rename(tmp,dst)
        changed << [dst,old]
      end
    rescue StandardError
      changed.reverse_each do |dst,old|
        File.exist?(old) ? FileUtils.copy_file(old,dst,true) : File.unlink(dst)
      end
      raise
    end
    changed.length
  end
end
