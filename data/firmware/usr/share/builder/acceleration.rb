# Network acceleration uses fw4's own defaults. No DNS or proxy settings are written.
require 'json'
require 'digest'
require 'tmpdir'

module Acceleration
  extend self
  FIELDS = %w[flow_offloading flow_offloading_hw fullcone fullcone6].freeze
  SECTION = 'firewall.@defaults[0]'
  TCP = '/proc/sys/net/ipv4/tcp_congestion_control'
  AVAILABLE = '/proc/sys/net/ipv4/tcp_available_congestion_control'
  CONF = '/etc/sysctl.d/99-builder-tcp.conf'
  UNDO = '/etc/builder-network-undo.json'
  KEY = 'net.ipv4.tcp_congestion_control'
  FLAG = %w[0 1 on off yes no true false].freeze

  def run(*argv)
    out = IO.popen(argv, err: File::NULL, &:read)
    out.strip if $?.success?
  rescue Errno::ENOENT
    nil
  end

  def enabled?(s)
    %w[1 yes true on].include?(s)
  end

  def firewall
    raise '找不到 fw4 默认配置' unless run('uci','-q','get',SECTION) == 'defaults'
    FIELDS.to_h { |k| [k,run('uci','-q','get',"#{SECTION}.#{k}")] }
  end

  def override
    return 'default' unless File.exist?(CONF)
    File.read(CONF).strip.match(/\Anet\.ipv4\.tcp_congestion_control=(bbr|cubic)\z/)&.[](1) ||
      raise('固件专用 TCP 文件已被其他程序修改')
  end

  def snapshot
    { 'firewall'=>firewall, 'tcp'=>override, 'active'=>File.read(TCP).strip }
  end

  def revision(state)
    Digest::SHA256.hexdigest(JSON.generate(state))
  end

  def counts(stream)
    sw = hw = 0
    stream.each_line do |line|
      if line.include?('[HW_OFFLOAD]')
        hw += 1
      elsif line.include?('[OFFLOAD]')
        sw += 1
      end
    end
    [sw,hw]
  end

  def sample
    File.open('/proc/net/nf_conntrack') { |io| counts(io) }
  rescue SystemCallError
    [nil,nil]
  end

  def rules
    result = { flow:false, ipv4:false, ipv6:false }
    IO.popen(['nft','list','table','inet','fw4'],err: File::NULL) do |io|
      io.each_line do |line|
        code = line.split(/\bcomment\b/,2).first.to_s
        result[:flow] = true if code.match?(/\bflow (?:add|offload) @/)
        next unless code.match?(/\bfullcone\b/)
        result[:ipv4] = true if code.match?(/\bipv4\b/)
        result[:ipv6] = true if code.match?(/\bipv6\b/)
      end
    end
    result if $?.success?
  rescue Errno::ENOENT
    nil
  end

  def status
    s = snapshot
    qos = []
    qos << 'EQoS' if enabled?(run('uci','-q','get','eqos.config.enabled'))
    qos << 'SQM' if run('uci','-q','show','sqm').to_s.match?(/\.enabled='?(1|on|true|yes)'?$/)
    s.merge(key:revision(s), available:File.read(AVAILABLE).split, counts:sample,
            rules:rules, qos:qos, undo:File.file?(UNDO),
            modules:%w[nft_flow_offload nft_fullcone tcp_bbr].select { |m| File.directory?('/sys/module/'+m) })
  end

  def write_file(path, text)
    temp = path+'.new'
    File.open(temp,'w',0600) { |f| f.write(text); f.fsync }
    File.rename(temp,path)
  end

  def write_firewall(values)
    return if values.empty?
    raise '请先在 LuCI 应用或撤销待提交的防火墙改动' unless run('uci','changes','firewall') == ''
    Dir.mktmpdir('fw-',DIR) do |dir|
      uci = ['uci','-q','-t',dir]
      values.each do |key,v|
        raise '防火墙字段无效' unless FIELDS.include?(key) && (v.nil? || FLAG.include?(v) || (key=='fullcone' && v=='2'))
        name = "#{SECTION}.#{key}"
        op = v ? ['set',"#{name}=#{v}"] : ['delete',name]
        raise '写入防火墙失败' unless run(*uci,*op)
      end
      raise '提交防火墙失败' unless run(*uci,'commit','firewall')
    end
    raise 'fw4 配置检查失败' unless run('fw4','check')
    raise '重新加载防火墙失败' unless run('/etc/init.d/firewall','reload')
  end

  def default_tcp
    value = nil
    (Dir.glob('/etc/sysctl.d/*.conf').sort + ['/etc/sysctl.conf']).each do |path|
      next if path == CONF || !File.file?(path)
      File.foreach(path) do |line|
        match = line.match(/^\s*net\.ipv4\.tcp_congestion_control\s*=\s*(\w+)/)
        value = match[1] if match
      end
    end
    value || 'cubic'
  end

  def write_tcp(mode, active)
    raise '当前内核不支持该 TCP 算法' unless File.read(AVAILABLE).split.include?(active)
    if mode != 'default' && File.file?('/etc/sysctl.conf') &&
       File.foreach('/etc/sysctl.conf').any? { |line| line.match?(/^\s*net\.ipv4\.tcp_congestion_control\s*=/) }
      raise '已有 /etc/sysctl.conf 设置，请先处理其中的 TCP 算法，避免重启后被覆盖'
    end
    if mode == 'default'
      File.unlink(CONF) if File.exist?(CONF)
    else
      raise 'TCP 算法无效' unless %w[bbr cubic].include?(mode)
      write_file(CONF,"#{KEY}=#{mode}\n")
    end
    File.write(TCP,active)
    raise 'TCP 算法没有生效' unless File.read(TCP).strip == active
  end

  def target(before, changes)
    raise '设置无效' unless changes.is_a?(Hash) && (changes.keys - FIELDS - ['tcp']).empty?
    fw = before['firewall'].dup
    changes.each do |key,v|
      next if key == 'tcp'
      raise '仅接受开关值' unless %w[0 1].include?(v)
      fw[key] = v
    end
    if (changes.keys & FIELDS.first(2)).any? && enabled?(fw['flow_offloading_hw']) && !enabled?(fw['flow_offloading'])
      raise '硬件卸载需同时启用软件卸载'
    end
    mode = changes.fetch('tcp',before['tcp'])
    raise 'TCP 算法无效' unless %w[default bbr cubic].include?(mode)
    active = changes.key?('tcp') ? (mode=='default' ? default_tcp : mode) : before['active']
    { 'firewall'=>fw, 'tcp'=>mode, 'active'=>active }
  end

  def transition(from, to)
    delta = to.fetch('firewall').reject { |k,v| from['firewall'][k]==v }
    raise '无法安全恢复原有值' unless delta.keys.all? { |k| (v=from['firewall'][k]).nil? || FLAG.include?(v) || (k=='fullcone' && v=='2') }
    write_firewall(delta)
    if from['tcp']!=to['tcp'] || from['active']!=to['active']
      write_tcp(to['tcp'],to['active'])
    end
  end

  def apply(request, restore)
    before = snapshot
    raise '当前设置已变化，请刷新' unless request['key']==revision(before)
    if restore
      saved = JSON.parse(File.read(UNDO))
      raise '设置已在其他位置更改，无法安全恢复' unless saved['after']==before
      after = saved.fetch('before')
    else
      after = target(before,request['values'])
    end
    raise '没有需要应用的更改' if before == after
    begin
      transition(before,after)
      raise '设置回读不一致' unless snapshot == after
      if restore
        File.unlink(UNDO)
      else
        write_file(UNDO,JSON.generate(before:before,after:after))
      end
    rescue StandardError => error
      begin
        transition(snapshot,before)
        raise unless snapshot == before
      rescue StandardError
        raise '操作失败，自动回退未完成，请核对防火墙和 TCP 设置'
      end
      raise error
    end
    {message:restore ? '已恢复上次应用前的设置。' : '已应用。TCP 算法影响本机新连接。'}
  end
end
