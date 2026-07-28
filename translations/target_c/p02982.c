#include <stdio.h>
#include <math.h>

int main(){
   int n,d,i,j,k,x[10][10],l,ls,ans;
    
   scanf("%d %d",&n,&d);
   for (i=0;i<n;i++)
      for (j=0;j<d;j++) scanf("%d",&x[i][j]);
   for (ans=i=0;i<n;i++)
      for (j=i+1;j<n;j++) {
         for (l=k=0;k<d;k++) l+=(x[i][k]-x[j][k])*(x[i][k]-x[j][k]);
         ls=sqrt(l);
         if (ls*ls==l) ans++;
      }
   printf("%d\n",ans);
   return 0;
}
