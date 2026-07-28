#include <stdio.h>

int main(){
	int i, j, n, ans=10000000;
	scanf("%d",&n);
	int x[n],t[101];
	for(i=0;i<n;i++) scanf("%d",&x[i]);
	for(i=0;i<101;i++) t[i]=0;
	for(i=0;i<101;i++) 
		for(j=0;j<n;j++) t[i]+=(x[j]-i)*(x[j]-i);
	for(i=0;i<101;i++) if(t[i]<ans) ans=t[i];
	printf("%d",ans);
}
