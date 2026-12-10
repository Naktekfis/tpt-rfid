import { FusesPlugin } from '@electron-forge/plugin-fuses';
import { FuseV1Options, FuseVersion } from '@electron/fuses';

export default {
  packagerConfig: {
    name: 'Admin Lab Fabrikasi TF ITB',
    executableName: 'admin-lab',
    appBundleId: 'id.my.labfabrikasi.admin',
    icon: 'assets/icon', // .ico on Windows, .png elsewhere
    asar: true,
    // Ship only the shell: no tests, lockfile, or anything else from the repo.
    ignore: [/^\/(node_modules|tests|out|forge\.config\.mjs|package-lock\.json|README\.md|\.gitignore)(\/|$)/],
  },
  makers: [
    {
      name: '@electron-forge/maker-squirrel',
      config: { name: 'admin_lab', setupIcon: 'assets/icon.ico', iconUrl: 'https://raw.githubusercontent.com/Naktekfis/tpt-rfid/main/desktop/assets/icon.ico' },
    },
    {
      name: '@electron-forge/maker-deb',
      config: {
        options: {
          name: 'admin-lab', productName: 'Admin Lab Fabrikasi TF ITB', genericName: 'Admin Lab',
          maintainer: 'Naktekfis', homepage: 'https://admin.labfabrikasi-itb.my.id/admin',
          icon: 'assets/icon.png', categories: ['Office'], bin: 'admin-lab',
        },
      },
    },
    { name: '@electron-forge/maker-zip', platforms: ['win32', 'linux'] },
  ],
  plugins: [
    new FusesPlugin({
      version: FuseVersion.V1,
      [FuseV1Options.RunAsNode]: false,
      [FuseV1Options.EnableCookieEncryption]: true,
      [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
      [FuseV1Options.EnableNodeCliInspectArguments]: false,
      [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: true,
      [FuseV1Options.OnlyLoadAppFromAsar]: true,
    }),
  ],
};
